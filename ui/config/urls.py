from django.urls import include, path

urlpatterns = [
    path("", include("ordering.urls")),                 # customer pages (QR ordering, mobile)
    path("staff/", include("staff.urls")),              # login + Kitchen, Cashier, Waiter
    path("staff/manage/", include("management.urls")),  # Manager-only pages
]
