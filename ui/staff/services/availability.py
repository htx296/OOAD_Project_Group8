"""Kitchen rules: item availability (UC09).

Rules for this screen:
- Only ACTIVE items in ACTIVE categories are shown (hiding a category hides its items).
- The Kitchen may change only `is_available`. Name, price, etc. belong to the Manager.
- Nothing is cached: customers read the same database column on their next click.
"""
from django.db.models import Count, Q
from django.utils import timezone

from management.models import Category, MenuItem


def _visible_items():
    """Items the Kitchen may see: active item AND active category."""
    return MenuItem.objects.filter(is_active=True, category__is_active=True)


def _serialize_item(item: MenuItem) -> dict:
    # Same keys the card template already uses (`i.id`, `i.category`, ...).
    return {
        "id": item.item_id,
        "name": item.name,
        "price": item.price,
        "icon": item.icon,
        "is_available": item.is_available,
        "category": item.category.name,
    }


def list_items(q: str = "", cat: str = "") -> list[dict]:
    """Items for the screen, optionally filtered by name text `q` and category id `cat`."""
    # select_related joins the category in the same query (no extra query per card).
    qs = _visible_items().select_related("category")
    q = (q or "").strip()
    if q:
        qs = qs.filter(name__icontains=q)  # case-insensitive "contains"
    try:
        cat_id = int(cat)
    except (TypeError, ValueError):
        cat_id = None  # ignore a missing or garbage value instead of crashing
    if cat_id is not None:
        qs = qs.filter(category_id=cat_id)
    qs = qs.order_by("category__display_order", "category_id", "item_id")
    return [_serialize_item(item) for item in qs]


def get_counts() -> tuple[int, int]:
    """(sold_out_count, total_count) for the page header. Not affected by the filters."""
    # One query: COUNT(*) and COUNT(*) restricted to sold-out rows.
    totals = _visible_items().aggregate(
        total=Count("item_id"),
        sold_out=Count("item_id", filter=Q(is_available=False)),
    )
    return totals["sold_out"], totals["total"]


def list_categories() -> list[dict]:
    """Active categories for the filter drop-down (the model's default order is used)."""
    return [{"id": c.category_id, "name": c.name} for c in Category.objects.filter(is_active=True)]


def set_availability(item_id: int, available: bool) -> dict | None:
    """Mark one item Available / Sold Out. Return the item for its card, or None if not found."""
    # update() is one atomic UPDATE ... WHERE. It does not run save(), so the
    # auto_now field `updated_at` is not touched by itself: we set it here.
    # exclude(): choosing the current status changes nothing (UC09 A2).
    _visible_items().filter(item_id=item_id).exclude(is_available=available).update(
        is_available=available, updated_at=timezone.now()
    )
    item = _visible_items().select_related("category").filter(item_id=item_id).first()
    if item is None:
        return None  # unknown item, or hidden item/category
    return _serialize_item(item)
