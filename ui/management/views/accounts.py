"""Staff accounts page (UC14, V_StaffAccountPage). The rules are in management/services/accounts.py."""
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from management.services import accounts as svc
from management.views.common import _ctx
from staff.auth import staff_required

ROLE_CLASS = {"Manager": "role-manager", "Cashier": "role-cashier", "Kitchen": "role-kitchen", "Waiter": "role-waiter"}
TABLE = "staff/manage/partials/accounts_table.html"
FORM = "staff/manage/partials/account_form.html"


def _accounts_ctx(request, flash_id=None, **extra):
    p = request.GET if request.method == "GET" else request.POST
    f = {"q": p.get("q", "").strip(), "role": p.get("role", "")}
    rows = [{**s, "role_class": ROLE_CLASS[s["role"]], "flash": s["id"] == flash_id,
             "is_me": s["id"] == request.staff_user.staff_id}
            for s in svc.list_accounts(**f)]
    return {"staff": rows, "f": f, "filtered": any(f.values()), **extra}


def _table_response(request, message, kind="success", flash_id=None):
    resp = render(request, TABLE, _accounts_ctx(request, flash_id, toast_msg=message, toast_kind=kind))
    resp["HX-Trigger"] = "closeAccountModal"
    return resp


def _form(request, acct=None, values=None, errors=None):
    """The form never receives a password back, not even after a validation error."""
    if values is None:
        values = {"full_name": acct.full_name, "username": acct.username, "role": acct.role.role_name} if acct else {"role": "Waiter"}
    resp = render(request, FORM, {"acct": acct, "v": values, "errors": errors or {}, "roles": list(ROLE_CLASS),
                                  "min_pw": svc.PASSWORD_MIN})
    if errors:  # put the form back into the open modal instead of the table
        resp["HX-Retarget"] = "#accAction-body"
        resp["HX-Reswap"] = "innerHTML"
    return resp


def _posted_values(request):
    # The form's role field is called "staff_role": the page's filter form, sent along with
    # hx-include, already uses "role" for the role filter.
    return {"full_name": request.POST.get("full_name", ""), "username": request.POST.get("username", ""),
            "role": request.POST.get("staff_role", ""), "password": request.POST.get("password", "")}


@staff_required("Manager")
def accounts(request):
    return render(request, "staff/manage/accounts.html",
                  _ctx(request, "accounts", roles=list(ROLE_CLASS), **_accounts_ctx(request)))


@staff_required("Manager")
def accounts_partial(request):
    return render(request, TABLE, _accounts_ctx(request))


@staff_required("Manager")
def account_create(request):
    if request.method != "POST":
        return _form(request)
    acct, errors = svc.create_account(_posted_values(request))
    if errors:
        return _form(request, values=_posted_values(request) | {"password": ""}, errors=errors)
    return _table_response(request, f"Account “{acct.username}” created for {acct.full_name}.", flash_id=acct.staff_id)


@staff_required("Manager")
def account_edit(request, pk):
    acct = svc.get_account(pk)
    if acct is None:
        raise Http404
    if request.method != "POST":
        return _form(request, acct)
    saved, errors, signed_out = svc.update_account(pk, _posted_values(request), actor_id=request.staff_user.staff_id)
    if errors:
        return _form(request, acct, values=_posted_values(request) | {"password": ""}, errors=errors)
    if signed_out and pk == request.staff_user.staff_id:
        # The Manager set a new password for their own account: their session has ended too.
        return HttpResponse(status=204, headers={"HX-Redirect": reverse("staff:login")})
    msg = f"{saved.full_name}: changes saved."
    if signed_out:
        msg += " They were signed out and must log in again."
    return _table_response(request, msg, flash_id=saved.staff_id)


@staff_required("Manager")
@require_POST
def account_toggle(request, pk):
    to = request.POST.get("to")
    if to not in ("0", "1"):
        return HttpResponseBadRequest("Missing state.")
    active = to == "1"
    try:
        acct = svc.set_active(pk, active, actor_id=request.staff_user.staff_id)
    except svc.AccountError as exc:
        return _table_response(request, str(exc), kind="error")
    msg = (f"{acct.full_name} can log in again." if acct.is_active
           else f"{acct.full_name} was deactivated and signed out everywhere.")
    return _table_response(request, msg, flash_id=acct.staff_id)
