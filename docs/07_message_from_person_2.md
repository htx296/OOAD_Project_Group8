# Message from Person 2

Hi everyone, Person 2's tasks (UC01, UC03, UC05, UC06 and UC12) are finished and on the branch `customer-history`. Three things to know before we merge:

1. **Everyone: the first scan now opens the contact page, not the menu.**
   The customer can enter a name and phone or press Skip, then sees the menu. Scanning again during the same visit goes straight to the menu. If you have a test that scans a table for the first time and expects the menu, change it to expect `ordering:contact`. The old tests in `ui/ordering/` and `ui/staff/tests.py` are already updated on our branch.

2. **Person 1: "served today" on the Waiter page may show 0 on MySQL.**
   In `ui/staff/services/waiter.py`, the filter `served_at__date=timezone.localdate()` needs MySQL's time zone tables, which are often not installed. SQLite does not show the problem. Please compare with the start and end of the day instead. You can copy the way `ui/staff/services/cashier.py` does it (look for `start` and `end`).

3. **Whoever updates the documents: the Undo address is gone.**
   We removed `cart/restore/` because it is not in the report. Please delete its row from the table in `docs/04_url_htmx_contract.md`.

We tried merging with `feature/kitchen_and_waiter` as it is on GitHub on 21 December 2026, and there were no conflicts. We have not run the tests on the merged code yet, so please run all of them after merging.
