from django.urls import path

from . import views

app_name = "management"
urlpatterns = [
    path("menu/", views.menu, name="menu"),
    path("menu/items/", views.items_partial, name="items_partial"),
    path("menu/items/save/", views.item_save, name="item_save"),
    path("menu/items/<int:pk>/<str:action>/", views.item_action, name="item_action"),
    path("menu/categories/", views.categories_partial, name="categories_partial"),
    path("menu/categories/save/", views.category_save, name="category_save"),
    path("menu/categories/<int:pk>/toggle/", views.category_toggle, name="category_toggle"),
    path("accounts/", views.accounts, name="accounts"),
    path("accounts/table/", views.accounts_partial, name="accounts_partial"),
    path("accounts/<int:pk>/role/", views.account_role, name="account_role"),
    path("accounts/<int:pk>/password/", views.account_password, name="account_password"),
    path("accounts/<int:pk>/toggle/", views.account_toggle, name="account_toggle"),
    path("reports/", views.reports, name="reports"),
    path("reports/data/", views.reports_partial, name="reports_partial"),
    path("reports/export/", views.reports_export, name="reports_export"),
]
