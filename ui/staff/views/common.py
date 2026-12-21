"""Shared by the staff pages."""
from staff.services import common as common_rules


def _badges(staff_user=None):
    return common_rules.get_staff_badges(staff_user)
