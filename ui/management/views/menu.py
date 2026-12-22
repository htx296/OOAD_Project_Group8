"""Menu and categories page (UC13, V_MenuManagementPage). The rules are in management/services/menu.py."""
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.http import require_POST

from management.services import menu as svc
from management.views.common import _ctx
from staff.auth import staff_required

ITEMS_TABLE = "staff/manage/partials/items_table.html"
CATS_TABLE = "staff/manage/partials/categories_table.html"


def _filters(request):
    # The filter form is sent along with every action (hx-include), so read both GET and POST.
    p = request.GET if request.method == "GET" else request.POST
    return {"q": p.get("q", "").strip(), "category": p.get("category", ""), "status": p.get("status", "")}


def _items_ctx(request, **extra):
    f = _filters(request)
    return {"items": svc.list_items(**f), "f": f, "filtered": any(f.values()), **extra}


def _toast(resp_ctx, message, kind="success"):
    resp_ctx.update(toast_msg=message, toast_kind=kind)
    return resp_ctx


def _items_response(request, message=None, kind="success", trigger=None):
    ctx = _items_ctx(request)
    if message:
        _toast(ctx, message, kind)
    resp = render(request, ITEMS_TABLE, ctx)
    if trigger:
        resp["HX-Trigger"] = trigger
    return resp


def _cats_response(request, message=None, kind="success", trigger=None):
    ctx = {"categories": svc.list_categories()}
    if message:
        _toast(ctx, message, kind)
    resp = render(request, CATS_TABLE, ctx)
    if trigger:
        resp["HX-Trigger"] = trigger
    return resp


def _form_errors(request, target, errors):
    """Validation failed: show the messages inside the open modal; the table stays as it is."""
    resp = render(request, "staff/manage/partials/form_errors.html", {"errors": errors})
    resp["HX-Retarget"] = target
    resp["HX-Reswap"] = "innerHTML"
    return resp


@staff_required("Manager")
def menu(request):
    ctx = _ctx(request, "menu", categories_all=svc.list_categories(), categories=svc.list_categories(),
               tab=request.GET.get("tab", "items"), **_items_ctx(request))
    return render(request, "staff/manage/menu.html", ctx)


@staff_required("Manager")
def items_partial(request):
    return render(request, ITEMS_TABLE, _items_ctx(request))


@staff_required("Manager")
@require_POST
def item_save(request):
    pk = request.POST.get("id", "")
    item_id = svc.parse_id(pk)
    if pk and item_id is None:  # only an empty id means "new item"
        return _form_errors(request, "#itemForm-errors", {"general": "This item no longer exists. Reload the page."})
    upload = request.FILES.get("image") or None
    item, errors = svc.save_item(item_id, request.POST, upload)
    if errors:
        return _form_errors(request, "#itemForm-errors", errors)
    verb = "updated" if item_id else "added"
    return _items_response(request, f"“{item.name}” {verb}.", trigger="menuItemSaved")


@staff_required("Manager")
@require_POST
def item_action(request, pk, action):
    to = request.POST.get("to")
    if action in ("active", "available") and to not in ("0", "1"):
        return HttpResponseBadRequest("Missing state.")
    if action == "active":
        item = svc.set_item_active(pk, to == "1")
        if item is None:
            raise Http404
        state = "shown on" if item.is_active else "hidden from"
        return _items_response(request, f"“{item.name}” is {state} the customer menu.")
    if action == "available":
        item = svc.set_item_available(pk, to == "1")
        if item is None:
            raise Http404
        return _items_response(request, f"“{item.name}” is {'Available' if item.is_available else 'Sold Out'}.")
    if action == "delete":
        result, name = svc.delete_item(pk)
        if result == "missing":
            raise Http404
        if result == "deleted":
            return _items_response(request, f"“{name}” deleted.")
        return _items_response(request, f"“{name}” was already ordered or is in a cart, so it was deactivated instead.",
                               kind="warning")
    raise Http404


@staff_required("Manager")
def categories_partial(request):
    return render(request, CATS_TABLE, {"categories": svc.list_categories()})


@staff_required("Manager")
@require_POST
def category_save(request):
    pk = request.POST.get("id", "")
    cat_id = svc.parse_id(pk)
    if pk and cat_id is None:
        return _form_errors(request, "#catForm-errors", {"name": "This category no longer exists. Reload the page."})
    cat, error = svc.save_category(cat_id, request.POST.get("name", ""))
    if error:
        return _form_errors(request, "#catForm-errors", {"name": error})
    return _cats_response(request, f"Category “{cat.name}” saved.", trigger="categorySaved")


@staff_required("Manager")
@require_POST
def category_toggle(request, pk):
    to = request.POST.get("to")
    if to not in ("0", "1"):
        return HttpResponseBadRequest("Missing state.")
    cat = svc.set_category_active(pk, to == "1")
    if cat is None:
        raise Http404
    msg = (f"“{cat.name}” and its items are shown to customers again." if cat.is_active
           else f"“{cat.name}” and all its items are hidden from customers.")
    resp = _cats_response(request, msg)
    resp["HX-Trigger"] = "categoriesChanged"  # the Items tab reloads its category names and states
    return resp
