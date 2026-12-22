from django.urls import path

from .views import availability, cashier, common, history, kitchen, login, waiter

app_name = "staff"
urlpatterns = [
    path("login/", login.login, name="login"),
    path("logout/", login.logout, name="logout"),
    path("badges/", common.nav_badges, name="nav_badges"),
    # Kitchen
    path("kitchen/queue/", kitchen.kitchen_queue, name="kitchen_queue"),
    path("kitchen/queue/list/", kitchen.kitchen_queue_partial, name="kitchen_queue_partial"),
    path("kitchen/queue/<int:order_id>/confirm/", kitchen.kitchen_confirm, name="kitchen_confirm"),
    path("kitchen/queue/reject/", kitchen.kitchen_reject, name="kitchen_reject"),
    path("kitchen/prep/", kitchen.kitchen_prep, name="kitchen_prep"),
    path("kitchen/prep/board/", kitchen.kitchen_prep_partial, name="kitchen_prep_partial"),
    path("kitchen/prep/<int:order_id>/advance/", kitchen.kitchen_prep_advance, name="kitchen_prep_advance"),
    path("kitchen/availability/", availability.availability, name="availability"),
    path("kitchen/availability/list/", availability.availability_list, name="availability_list"),
    path("kitchen/availability/<int:item_id>/toggle/", availability.availability_toggle, name="availability_toggle"),
    # Cashier
    path("cashier/", cashier.cashier, name="cashier"),
    path("cashier/body/", cashier.cashier_partial, name="cashier_partial"),
    path("cashier/<int:order_id>/confirm/", cashier.cashier_confirm, name="cashier_confirm"),
    path("history/", history.history, name="history"),
    path("history/list/", history.history_partial, name="history_partial"),
    path("history/release/<int:table_id>/", history.release_table, name="release_table"),
    path("history/<int:order_id>/", history.history_detail, name="history_detail"),
    # Waiter
    path("waiter/tasks/", waiter.waiter_tasks, name="waiter_tasks"),
    path("waiter/tasks/list/", waiter.waiter_tasks_partial, name="waiter_tasks_partial"),
    path("waiter/tasks/<int:order_id>/serve/", waiter.waiter_serve, name="waiter_serve"),
]
