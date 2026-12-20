"""Shared template filters. Usage: {% load cafe %} then {{ amount|vnd }}, {{ order.status|status_class }}."""
from django import template

register = template.Library()


@register.filter
def vnd(amount):
    try:
        return f"{int(amount):,} ₫"
    except (TypeError, ValueError):
        return amount


@register.filter
def status_class(status):
    """'Awaiting Payment' -> 'status-awaiting-payment' (see static/css/app.css)."""
    return "status-" + str(status).lower().replace(" ", "-")


@register.filter
def mul(a, b):
    return a * b


@register.filter
def divmod_mmss(seconds):
    """581 -> '09:41' (countdown initial value, rendered server-side before JS ticks)."""
    try:
        m, s = divmod(max(0, int(seconds)), 60)
        return f"{m:02d}:{s:02d}"
    except (TypeError, ValueError):
        return "00:00"
