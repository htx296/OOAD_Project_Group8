"""Role-based sidebar navigation for staff/base_staff.html.

nav_for(role) returns the items a role may see (role-based access control,
NFR Security). Keys are used as `active_nav` in each view's context.
URL names are resolved lazily so pages can be added independently.
"""
from django.urls import NoReverseMatch, reverse

_ITEMS = {
    # key: (label, icon, url name, roles)
    "queue":        ("Order Queue",          "bi-inbox",           "staff:kitchen_queue",  {"Kitchen"}),
    "preparation":  ("Preparation",          "bi-fire",            "staff:kitchen_prep",   {"Kitchen"}),
    "availability": ("Item Availability",    "bi-toggle-on",       "staff:availability",   {"Kitchen"}),
    "cashier":      ("Cash Verification",    "bi-cash-coin",       "staff:cashier",        {"Cashier", "Manager"}),
    "history":      ("Orders & Transactions", "bi-clock-history",  "staff:history",        {"Cashier", "Manager"}),
    "tasks":        ("Service Tasks",        "bi-bell",            "staff:waiter_tasks",   {"Waiter"}),
    "menu":         ("Menu Management",      "bi-journal-richtext", "management:menu",     {"Manager"}),
    "accounts":     ("Staff Accounts",       "bi-people",          "management:accounts",  {"Manager"}),
    "reports":      ("Sales Reports",        "bi-bar-chart-line",  "management:reports",   {"Manager"}),
}

SHORT = {"queue": "Queue", "preparation": "Prep", "availability": "Stock", "cashier": "Cash", "history": "History",
         "tasks": "Tasks", "menu": "Menu", "accounts": "Staff", "reports": "Reports"}  # bottom-bar labels (phones)

DEMO_USERS = {
    "Kitchen": {"name": "Le Anh Tuan", "role": "Kitchen"},
    "Cashier": {"name": "Tran Van Minh", "role": "Cashier"},
    "Waiter": {"name": "Vo Ngoc Lan", "role": "Waiter"},
    "Manager": {"name": "Nguyen Thi Hoa", "role": "Manager"},
}


def nav_for(role, badges=None):
    badges = badges or {}
    items = []
    for key, (label, icon, url_name, roles) in _ITEMS.items():
        if role not in roles:
            continue
        try:
            url = reverse(url_name)
        except NoReverseMatch:
            url = "#"
        items.append({"key": key, "label": label, "short": SHORT.get(key, label), "icon": icon, "url": url, "badge": badges.get(key)})
    return items


def staff_context(role, active_nav, **extra):
    """Common context for every staff page."""
    ctx = {"user": DEMO_USERS[role], "nav_items": nav_for(role, extra.pop("badges", None)), "active_nav": active_nav}
    ctx.update(extra)
    return ctx
