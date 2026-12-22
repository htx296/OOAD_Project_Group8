from django.urls import path

from .views import accounts, menu, reports

app_name = "management"
urlpatterns = [
    path("menu/", menu.menu, name="menu"),
    path("menu/items/", menu.items_partial, name="items_partial"),
    path("menu/items/save/", menu.item_save, name="item_save"),
    path("menu/items/<int:pk>/<str:action>/", menu.item_action, name="item_action"),
    path("menu/categories/", menu.categories_partial, name="categories_partial"),
    path("menu/categories/save/", menu.category_save, name="category_save"),
    path("menu/categories/<int:pk>/toggle/", menu.category_toggle, name="category_toggle"),
    path("accounts/", accounts.accounts, name="accounts"),
    path("accounts/table/", accounts.accounts_partial, name="accounts_partial"),
    path("accounts/create/", accounts.account_create, name="account_create"),
    path("accounts/<int:pk>/edit/", accounts.account_edit, name="account_edit"),
    path("accounts/<int:pk>/toggle/", accounts.account_toggle, name="account_toggle"),
    path("reports/", reports.reports, name="reports"),
    path("reports/data/", reports.reports_partial, name="reports_partial"),
    path("reports/export/", reports.reports_export, name="reports_export"),
]
