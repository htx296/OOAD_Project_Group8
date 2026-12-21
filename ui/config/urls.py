from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from config.health import healthz

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("", include("ordering.urls")),                 # customer pages (QR ordering, mobile)
    path("staff/", include("staff.urls")),              # login + Kitchen, Cashier, Waiter
    path("staff/manage/", include("management.urls")),  # Manager-only pages
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)   # pictures; only with DEBUG
