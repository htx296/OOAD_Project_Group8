"""Shared by the Manager pages."""
from config.nav import staff_context


def _ctx(request, key, **extra):
    return staff_context(request, key, **extra)
