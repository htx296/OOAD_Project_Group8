"""Staff accounts (UC14)."""
import copy

from django.http import Http404
from django.shortcuts import render

from config import mock_data as md
from management.views.common import _ctx
from staff.auth import staff_required


STAFF = copy.deepcopy(md.STAFF)


ROLE_CLASS = {"Manager": "role-manager", "Cashier": "role-cashier", "Kitchen": "role-kitchen", "Waiter": "role-waiter"}


def _accounts_ctx(request):
    p = request.POST or request.GET
    q, role = p.get("q", "").strip().lower(), p.get("role", "")
    rows = []
    flash_id = getattr(request, "flash_id", None)
    p = {**p.dict(), "flash_id": flash_id} if hasattr(p, "dict") else p
    for s in ([] if p.get("demo") == "empty" else STAFF):
        if q and q not in s["name"].lower() and q not in s["username"].lower():
            continue
        if role and s["role"] != role:
            continue
        initials = "".join(w[0] for w in s["name"].split()[-2:]).upper()
        rows.append({**s, "initials": initials, "role_class": ROLE_CLASS[s["role"]], "flash": s["id"] == p.get("flash_id")})
    return {"staff": rows, "f": p, "demo_empty": p.get("demo") == "empty", "filtered": bool(q or role)}


@staff_required("Manager")
def accounts(request):
    return render(request, "staff/manage/accounts.html",
                  _ctx(request, "accounts", roles=list(ROLE_CLASS), **_accounts_ctx(request)))


@staff_required("Manager")
def accounts_partial(request):
    return render(request, "staff/manage/partials/accounts_table.html", _accounts_ctx(request))


@staff_required("Manager")
def account_toggle(request, pk):
    if request.method == "POST":
        for s in STAFF:
            if s["id"] == pk:
                s["is_active"] = not s["is_active"]
    return render(request, "staff/manage/partials/accounts_table.html", _accounts_ctx(request))


def _staff_or_404(pk):
    for s in STAFF:
        if s["id"] == pk:
            return s
    raise Http404


def _account_response(request, staff, message):
    """Updated table + toast (OOB) and an HX-Trigger that closes the modal. Mock state only."""
    request.flash_id = staff["id"]
    resp = render(request, "staff/manage/partials/accounts_table.html",
                  {**_accounts_ctx(request), "toast_msg": message})
    resp["HX-Trigger"] = "closeAccountModal"
    return resp


def _retarget(resp):
    """Validation error: put the form (with errors) back into the modal instead of the table."""
    resp["HX-Retarget"] = "#accAction-body"
    resp["HX-Reswap"] = "innerHTML"
    return resp


@staff_required("Manager")
def account_role(request, pk):
    s = _staff_or_404(pk)
    if request.method == "POST":
        role = request.POST.get("new_role", "")
        if role not in ROLE_CLASS:
            return _retarget(render(request, "staff/manage/partials/account_role_form.html",
                                    {"s": s, "roles": list(ROLE_CLASS), "error": "Choose a valid role."}))
        old, s["role"] = s["role"], role
        return _account_response(request, s, f"{s['name']}: role changed from {old} to {role}.")
    return render(request, "staff/manage/partials/account_role_form.html", {"s": s, "roles": list(ROLE_CLASS)})


@staff_required("Manager")
def account_password(request, pk):
    s = _staff_or_404(pk)
    if request.method == "POST":
        pw = request.POST.get("password", "")
        if len(pw) < 8:
            return _retarget(render(request, "staff/manage/partials/account_password_form.html",
                                    {"s": s, "pw": pw, "error": "Temporary password must be at least 8 characters."}))
        s["must_change_password"] = True
        return _account_response(request, s, f"Temporary password set for {s['name']}. They must change it at next login.")
    return render(request, "staff/manage/partials/account_password_form.html", {"s": s, "pw": "Cafe#" + str(2026 + s["id"]) + "x"})
