from django.urls import path

from . import views

app_name = "ordering"
urlpatterns = [
    path("t/<str:table_token>/", views.scan, name="scan"),            # UC01
    path("contact/", views.contact, name="contact"),                 # UC01 optional contact step
    path("table-in-use/", views.table_in_use, name="table_in_use"),  # UC01 table lock held
    path("session-expired/", views.session_expired, name="session_expired"),  # UC01 session ended/expired
    path("menu/", views.menu, name="menu"),                          # UC02
    path("menu/item/<int:item_id>/", views.item_detail, name="item_detail"),
    path("cart/", views.cart, name="cart"),                          # UC03
    path("cart/add/<int:item_id>/", views.cart_add, name="cart_add"),
    path("cart/update/<int:cart_item_id>/", views.cart_update, name="cart_update"),
    path("cart/remove/<int:cart_item_id>/", views.cart_remove, name="cart_remove"),
    path("cart/restore/", views.cart_restore, name="cart_restore"),
    path("cart/submit/", views.cart_submit, name="cart_submit"),     # UC04
    path("order/<int:order_id>/pay/", views.payment, name="payment"),  # UC05
    path("order/<int:order_id>/status/", views.status, name="status_order"),
    path("order/<int:order_id>/status/tracker/", views.status_tracker, name="status_tracker"),
    path("order/status/", views.status, name="status"),              # UC06
]
