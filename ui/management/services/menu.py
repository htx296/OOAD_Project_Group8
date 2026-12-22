"""UC13 Manage Menu and Categories: the rules (C_MenuController in the report).

The views only read the form and show the result; every check and every save is here.
The first version has no menu cache: customer pages read the menu from the database,
so a saved change is visible on the next page load (docs/06_team_tasks.md, section 4).
"""
import os
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError

from management.models import Category, MenuItem
from ordering.models import CartItem, OrderItem

NAME_MAX = 120                   # menu_items.name
DESCRIPTION_MAX = 200            # same limit as the form
CATEGORY_NAME_MAX = 100          # categories.name
PRICE_MAX = Decimal("99999999")  # DECIMAL(10,2) holds at most 8 digits before the point
IMAGE_MAX_BYTES = 2 * 1024 * 1024
IMAGE_MAX_PIXELS = 40_000_000    # a small file can still unpack to gigabytes of memory
IMAGE_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
IMAGE_DIR = "menu"               # pictures are saved in MEDIA_ROOT/menu/


def parse_id(raw) -> int | None:
    """A row id sent by a page, or None. isdigit() alone lets through "²" and endless numbers."""
    raw = str(raw or "")
    return int(raw) if raw.isascii() and raw.isdecimal() and len(raw) < 19 else None


# ------------------------------------------------------------------ reading
def is_referenced(item_id: int) -> bool:
    """True if the item is in any order or any cart (UC13 S3)."""
    return (OrderItem.objects.filter(item_id=item_id).exists()
            or CartItem.objects.filter(item_id=item_id).exists())


def list_items(q: str = "", category: str = "", status: str = "") -> list[dict]:
    qs = MenuItem.objects.select_related("category").order_by("category__display_order", "category_id", "item_id")
    q = (q or "").strip()
    if q:
        qs = qs.filter(name__icontains=q)
    category_id = parse_id(category)
    if category_id is not None:
        qs = qs.filter(category_id=category_id)
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)
    elif status == "soldout":
        qs = qs.filter(is_available=False)
    items = list(qs)
    ids = [i.item_id for i in items]
    used = set(OrderItem.objects.filter(item_id__in=ids).values_list("item_id", flat=True))
    used |= set(CartItem.objects.filter(item_id__in=ids).values_list("item_id", flat=True))
    return [{
        "id": i.item_id,
        "name": i.name,
        "description": i.description or "",
        "price": i.price,
        "price_input": int(i.price),       # the form takes whole VND
        "category_id": i.category_id,
        "category": i.category.name,
        "category_active": i.category.is_active,
        "image_url": i.image_url or "",
        "icon": i.icon,
        "is_available": i.is_available,
        "is_active": i.is_active,
        "ever_ordered": i.item_id in used,
    } for i in items]


def list_categories() -> list[dict]:
    qs = Category.objects.annotate(item_count=Count("items")).order_by("display_order", "category_id")
    return [{"id": c.category_id, "name": c.name, "icon": c.icon, "is_active": c.is_active,
             "item_count": c.item_count} for c in qs]


# ---------------------------------------------------------------- checking
def _parse_price(raw: str):
    raw = (raw or "").strip()
    try:
        price = Decimal(raw)
    except InvalidOperation:
        return None
    if not price.is_finite():  # "NaN" and "Infinity" are Decimals too; comparing "sNaN" raises
        return None
    return price if price == price.to_integral_value() else None


def check_image(upload) -> str | None:
    """Return the file extension to use, or raise ValueError with a message.

    The whole picture is decoded with Pillow, so a text file renamed to .jpg or a cut-off
    picture is refused.
    """
    from PIL import Image, UnidentifiedImageError

    if upload.size > IMAGE_MAX_BYTES:
        raise ValueError("The picture must be 2 MB or smaller.")
    try:
        upload.seek(0)
        with Image.open(upload) as img:
            fmt = img.format
            too_big = img.width * img.height > IMAGE_MAX_PIXELS
            if not too_big:
                img.verify()  # checks the file structure (PNG checksums)
        if not too_big:
            upload.seek(0)
            with Image.open(upload) as img:  # verify() does not decode, so open again
                img.load()
    except Image.DecompressionBombError:
        too_big = True
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ValueError("The file is not a JPG, PNG or WebP picture.")
    finally:
        upload.seek(0)
    if too_big:
        raise ValueError("The picture has too many pixels. Use a smaller one.")
    if fmt not in IMAGE_FORMATS:
        raise ValueError("The file is not a JPG, PNG or WebP picture.")
    return IMAGE_FORMATS[fmt]


def validate_item(data: dict, upload=None) -> tuple[dict, dict]:
    """UC13 S1/S2 step 2. Returns (clean values, errors by field)."""
    errors, clean = {}, {}
    name = (data.get("name") or "").strip()
    if not name:
        errors["name"] = "Enter an item name."
    elif len(name) > NAME_MAX:
        errors["name"] = f"The name can have at most {NAME_MAX} characters."
    clean["name"] = name

    price = _parse_price(data.get("price"))
    if price is None:
        errors["price"] = "Enter the price as a whole number of VND, e.g. 45000."
    elif price <= 0:
        errors["price"] = "The price must be greater than 0."
    elif price > PRICE_MAX:
        errors["price"] = "The price is too large."
    clean["price"] = price

    cat_id = parse_id(data.get("category_id"))
    category = None if cat_id is None else Category.objects.filter(pk=cat_id).first()
    if category is None:
        errors["category_id"] = "Choose an existing category."
    clean["category"] = category

    # A form sends each line break as CR LF; the textarea and the limit count it as one character.
    description = (data.get("description") or "").replace("\r\n", "\n").strip()
    if len(description) > DESCRIPTION_MAX:
        errors["description"] = f"The description can have at most {DESCRIPTION_MAX} characters."
    clean["description"] = description or None
    clean["is_available"] = bool(data.get("is_available"))
    clean["is_active"] = bool(data.get("is_active"))
    # What each switch showed when the form was opened ("1"/"0"), or None if not sent.
    clean["was_available"] = data.get("was_available")
    clean["was_active"] = data.get("was_active")

    clean["image_ext"] = None
    if upload is not None:
        try:
            clean["image_ext"] = check_image(upload)
        except ValueError as exc:
            errors["image"] = str(exc)
    return clean, errors


def validate_category(name: str, exclude_id: int | None = None) -> tuple[str, str | None]:
    """UC13 S4 step 2: the name is present and unique (ignoring upper/lower case)."""
    name = (name or "").strip()
    if not name:
        return name, "Enter a category name."
    if len(name) > CATEGORY_NAME_MAX:
        return name, f"The name can have at most {CATEGORY_NAME_MAX} characters."
    same = Category.objects.filter(name__iexact=name)
    if exclude_id:
        same = same.exclude(pk=exclude_id)
    if same.exists():
        return name, f"A category named “{name}” already exists."
    return name, None


# ----------------------------------------------------------------- saving
def _apply_switch(item: MenuItem, field: str, clean: dict, *, is_new: bool) -> None:
    """Set is_available / is_active from the form without undoing someone else's change."""
    was = clean[field.replace("is_", "was_")]
    if is_new:
        # UC13 S1: a new item is active and Available unless the Manager switched that off.
        setattr(item, field, True if was is None else clean[field])
    elif was is None or clean[field] != (was == "1"):
        setattr(item, field, clean[field])
    # else: the Manager did not touch the switch, so keep what is saved now (e.g. the
    # Kitchen marked the item Sold Out after the Manager opened the form).


def _save_image(upload, ext: str) -> str:
    """Save under a new random name, never the uploaded name. Returns the address for image_url."""
    name = default_storage.save(f"{IMAGE_DIR}/{uuid.uuid4().hex}{ext}", upload)
    return default_storage.url(name)


def _delete_image(url: str | None) -> None:
    """Remove a picture this page saved earlier. Other addresses are left alone."""
    prefix = default_storage.url(f"{IMAGE_DIR}/")
    if url and url.startswith(prefix):
        name = f"{IMAGE_DIR}/{os.path.basename(url)}"
        if default_storage.exists(name):
            default_storage.delete(name)


def save_item(item_id: int | None, data: dict, upload=None) -> tuple[MenuItem | None, dict]:
    """UC13 S1 (item_id is None) or S2. Returns (item, errors)."""
    clean, errors = validate_item(data, upload)
    item = None
    if item_id is not None:
        item = MenuItem.objects.filter(pk=item_id).first()
        if item is None:
            errors["general"] = "This item no longer exists. Reload the page."
    if errors:
        return None, errors

    new_url = _save_image(upload, clean["image_ext"]) if clean["image_ext"] else None
    old_url = None
    try:
        with transaction.atomic():
            if item is None:
                item = MenuItem(is_active=True)
            else:
                item = MenuItem.objects.select_for_update().get(pk=item_id)
            item.name = clean["name"]
            item.price = clean["price"]
            item.category = clean["category"]
            item.description = clean["description"]
            for field in ("is_available", "is_active"):  # Active can show a hidden item again
                _apply_switch(item, field, clean, is_new=item_id is None)
            if new_url:
                old_url, item.image_url = item.image_url, new_url
            item.save()
    except Exception:
        _delete_image(new_url)  # do not leave an unused picture behind
        raise
    _delete_image(old_url)
    return item, {}


def set_item_active(item_id: int, active: bool) -> MenuItem | None:
    updated = MenuItem.objects.filter(pk=item_id).update(is_active=active)
    return MenuItem.objects.filter(pk=item_id).first() if updated else None


def set_item_available(item_id: int, available: bool) -> MenuItem | None:
    """The page says which state it wants, so pressing a button on an old page can't do the opposite."""
    with transaction.atomic():
        item = MenuItem.objects.select_for_update().filter(pk=item_id).first()
        if item and item.is_available != available:
            item.is_available = available
            item.save(update_fields=["is_available", "updated_at"])
    return item


def delete_item(item_id: int) -> tuple[str, str]:
    """UC13 S3. Delete an item nobody ever used; otherwise only hide it (A2).

    Returns (result, item name), result is "deleted", "deactivated" or "missing".
    """
    with transaction.atomic():
        item = MenuItem.objects.select_for_update().filter(pk=item_id).first()
        if item is None:
            return "missing", ""
        name, url = item.name, item.image_url
        if not is_referenced(item_id):
            try:
                with transaction.atomic():
                    item.delete()
            except (ProtectedError, IntegrityError):
                pass  # someone added it to a cart a moment ago: hide it instead
            else:
                transaction.on_commit(lambda: _delete_image(url))
                return "deleted", name
        MenuItem.objects.filter(pk=item_id).update(is_active=False)
        return "deactivated", name


def save_category(category_id: int | None, name: str) -> tuple[Category | None, str | None]:
    """UC13 S4: add or rename. Returns (category, error)."""
    name, error = validate_category(name, category_id)
    if error:
        return None, error
    try:
        with transaction.atomic():
            if category_id is None:
                last = Category.objects.order_by("-display_order").values_list("display_order", flat=True).first()
                return Category.objects.create(name=name, display_order=(last or 0) + 1), None
            updated = Category.objects.filter(pk=category_id).update(name=name)
            if not updated:
                return None, "This category no longer exists. Reload the page."
            return Category.objects.get(pk=category_id), None
    except IntegrityError:  # the same name was saved at the same moment by someone else
        return None, f"A category named “{name}” already exists."


def set_category_active(category_id: int, active: bool) -> Category | None:
    """UC13 S4: show or hide a category. Hiding it hides all its items from customers.

    The page says which state it wants, so pressing a button on an old page can't do the opposite.
    """
    Category.objects.filter(pk=category_id).update(is_active=active)
    return Category.objects.filter(pk=category_id).first()
