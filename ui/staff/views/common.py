"""Shared by the staff pages."""
from django.shortcuts import render

from config.nav import staff_context
from staff.auth import staff_required
from staff.services import common as common_rules


def _badges(staff_user=None):
    return common_rules.get_staff_badges(staff_user)


@staff_required()  # every role: each staff page asks, the Waiter's too
def nav_badges(request):
    """The numbers in the menu, asked for again by every page with the staff menu."""
    ctx = staff_context(request, "", badges=_badges(request.staff_user))
    return render(request, "staff/partials/nav_badges.html", ctx)
