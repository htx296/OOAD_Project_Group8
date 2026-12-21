from django.urls import path

from . import views

app_name = "staff"
urlpatterns = [
    path("login/", views.login, name="login"),
    path("logout/", views.logout, name="logout"),
    # Kitchen
    path("kitchen/queue/", views.kitchen_queue, name="kitchen_queue"),
    path("kitchen/queue/list/", views.kitchen_queue_partial, name="kitchen_queue_partial"),
    path("kitchen/queue/<int:order_id>/confirm/", views.kitchen_confirm, name="kitchen_confirm"),
    path("kitchen/queue/reject/", views.kitchen_reject, name="kitchen_reject"),
    path("kitchen/prep/", views.kitchen_prep, name="kitchen_prep"),
    path("kitchen/prep/board/", views.kitchen_prep_partial, name="kitchen_prep_partial"),
    path("kitchen/prep/<int:order_id>/advance/", views.kitchen_prep_advance, name="kitchen_prep_advance"),
    path("kitchen/availability/", views.availability, name="availability"),
    path("kitchen/availability/list/", views.availability_list, name="availability_list"),
    path("kitchen/availability/<int:item_id>/toggle/", views.availability_toggle, name="availability_toggle"),
    # Cashier
    path("cashier/", views.cashier, name="cashier"),
    path("cashier/body/", views.cashier_partial, name="cashier_partial"),
    path("cashier/<int:order_id>/confirm/", views.cashier_confirm, name="cashier_confirm"),
    path("history/", views.history, name="history"),
    path("history/release/<int:table_id>/", views.release_table, name="release_table"),
    path("history/<int:order_id>/", views.history_detail, name="history_detail"),
    # Waiter
    path("waiter/tasks/", views.waiter_tasks, name="waiter_tasks"),
    path("waiter/tasks/list/", views.waiter_tasks_partial, name="waiter_tasks_partial"),
    path("waiter/tasks/<int:order_id>/serve/", views.waiter_serve, name="waiter_serve"),
]
