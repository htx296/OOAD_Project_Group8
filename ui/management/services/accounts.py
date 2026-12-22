"""UC14 Manage Staff Accounts: the rules (C_StaffController in the report).

Passwords are hashed with Django's hasher (StaffAccount.set_password) and are never
shown, logged or sent back to the page after they are saved.
"""
import re

from django.db import IntegrityError, transaction

from staff.auth import end_all_sessions
from staff.models import Role, RoleName, StaffAccount
from staff.services.waiter import lock_active_waiters

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,50}$")
FULL_NAME_MAX = 100
PASSWORD_MIN = 8   # docs/06_team_tasks.md, section 4
ROLE_NAMES = [RoleName.MANAGER, RoleName.CASHIER, RoleName.KITCHEN, RoleName.WAITER]


class AccountError(Exception):
    """A rule stopped the change. The message is safe to show to the Manager."""


def list_accounts(q: str = "", role: str = "") -> list[dict]:
    qs = StaffAccount.objects.select_related("role").order_by("role__role_id", "full_name", "staff_id")
    q = (q or "").strip()
    if q:
        qs = qs.filter(full_name__icontains=q) | qs.filter(username__icontains=q.lower())
    if role in ROLE_NAMES:
        qs = qs.filter(role__role_name=role)
    return [{"id": s.staff_id, "name": s.full_name, "username": s.username, "role": s.role.role_name,
             "is_active": s.is_active,
             "initials": "".join(w[0] for w in s.full_name.split()[-2:]).upper() or "?"} for s in qs]


def get_account(staff_id: int) -> StaffAccount | None:
    return StaffAccount.objects.select_related("role").filter(pk=staff_id).first()


def validate(data: dict, *, exclude_id: int | None, password_required: bool) -> tuple[dict, dict]:
    """UC14 step 5. Returns (clean values, errors by field)."""
    errors, clean = {}, {}
    full_name = " ".join((data.get("full_name") or "").split())
    if not full_name:
        errors["full_name"] = "Enter the full name."
    elif len(full_name) > FULL_NAME_MAX:
        errors["full_name"] = f"The full name can have at most {FULL_NAME_MAX} characters."
    clean["full_name"] = full_name

    username = (data.get("username") or "").strip().lower()  # login lower-cases what people type
    if not USERNAME_RE.match(username):
        errors["username"] = ("The username needs 3 to 50 characters: letters, digits, "
                              "dot, dash or underscore, e.g. waiter.lan.")
    else:
        taken = StaffAccount.objects.filter(username__iexact=username)
        if exclude_id:
            taken = taken.exclude(pk=exclude_id)
        if taken.exists():
            errors["username"] = f"The username “{username}” is already used. Choose another one."
    clean["username"] = username

    role = Role.objects.filter(role_name=data.get("role") or "").first()
    if role is None:
        errors["role"] = "Choose a role."
    clean["role"] = role

    password = data.get("password") or ""
    if password or password_required:
        if len(password) < PASSWORD_MIN:
            errors["password"] = f"The password must have at least {PASSWORD_MIN} characters."
    clean["password"] = password
    return clean, errors


def _lock_active_managers() -> list[int]:
    # Lock every active Manager row, so two Managers removing each other at the same moment
    # can't both succeed and leave nobody able to manage the system. Call this first in the
    # transaction, before locking the changed account: everyone then locks in the same order
    # (by staff_id) and two changes wait for each other instead of deadlocking.
    return list(StaffAccount.objects.select_for_update()
                .filter(role__role_name=RoleName.MANAGER, is_active=True)
                .order_by("staff_id")
                .values_list("staff_id", flat=True))


def _check_manager_kept(acct: StaffAccount, managers: list[int], *, losing_manager: bool, actor_id: int) -> None:
    if not losing_manager:
        return
    if acct.staff_id == actor_id:
        raise AccountError("You can't deactivate your own account or remove your own Manager role. "
                           "Ask another Manager to do it.")
    if not any(pk != acct.staff_id for pk in managers):
        raise AccountError("This is the last active Manager. Give another account the Manager role first.")


def create_account(data: dict) -> tuple[StaffAccount | None, dict]:
    clean, errors = validate(data, exclude_id=None, password_required=True)
    if errors:
        return None, errors
    acct = StaffAccount(username=clean["username"], full_name=clean["full_name"], role=clean["role"], is_active=True)
    acct.set_password(clean["password"])
    try:
        acct.save()
    except IntegrityError:  # the same username saved at the same moment
        return None, {"username": f"The username “{clean['username']}” is already used. Choose another one."}
    return acct, {}


def update_account(staff_id: int, data: dict, actor_id: int) -> tuple[StaffAccount | None, dict, bool]:
    """UC14 update. Returns (account, errors, signed_out).

    The existing password is kept unless a new one is entered. A new role or a new password
    signs the person out everywhere (UC14 A3), and a Waiter's open tasks go to another Waiter.
    """
    clean, errors = validate(data, exclude_id=staff_id, password_required=False)
    if errors:
        return None, errors, False
    try:
        with transaction.atomic():
            managers = _lock_active_managers()
            lock_active_waiters()  # before the changed account: same lock order as waiter assignment
            acct = StaffAccount.objects.select_for_update().select_related("role").filter(pk=staff_id).first()
            if acct is None:
                return None, {"general": "This account no longer exists. Reload the page."}, False
            role_changed = acct.role_id != clean["role"].role_id
            was_manager = acct.role.role_name == RoleName.MANAGER
            _check_manager_kept(acct, managers, losing_manager=role_changed and was_manager and acct.is_active,
                                actor_id=actor_id)
            acct.full_name, acct.username, acct.role = clean["full_name"], clean["username"], clean["role"]
            if clean["password"]:
                acct.set_password(clean["password"])
            acct.save()
            signed_out = role_changed or bool(clean["password"])
            if signed_out:
                end_all_sessions(staff_id)
    except AccountError as exc:
        return None, {"general": str(exc)}, False
    except IntegrityError:
        return None, {"username": f"The username “{clean['username']}” is already used. Choose another one."}, False
    return acct, {}, signed_out


def set_active(staff_id: int, active: bool, actor_id: int) -> StaffAccount:
    """UC14 A3: deactivate (keeping all history) or activate again."""
    with transaction.atomic():
        managers = _lock_active_managers()
        lock_active_waiters()  # before the changed account: same lock order as waiter assignment
        acct = StaffAccount.objects.select_for_update().select_related("role").filter(pk=staff_id).first()
        if acct is None:
            raise AccountError("This account no longer exists. Reload the page.")
        if acct.is_active == active:
            return acct
        if not active:
            _check_manager_kept(acct, managers, losing_manager=acct.role.role_name == RoleName.MANAGER, actor_id=actor_id)
            if acct.staff_id == actor_id:
                raise AccountError("You can't deactivate your own account.")
        acct.is_active = active
        acct.save(update_fields=["is_active", "updated_at"])
        if not active:
            end_all_sessions(staff_id)
    return acct
