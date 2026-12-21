# Notes from Person 2

Branch: `customer-history`. Finished: UC01, UC03, UC05, UC06, UC12.

1. **Everyone: the first scan opens the contact page, not the menu.**
   Scanning again during the same visit goes straight to the menu. Tests that scan a table for the first time and expect the menu must expect `ordering:contact`. The old tests in `ui/ordering/` and `ui/staff/tests.py` are already updated on this branch.

2. **Person 1: "served today" on the Waiter page may show 0 on MySQL.**
   In `ui/staff/services/waiter.py`, the filter `served_at__date=timezone.localdate()` needs MySQL's time zone tables, which are often not installed. SQLite does not show the problem. Compare with the start and end of the day instead, as in `ui/staff/services/cashier.py` (`start` and `end`).

3. **Whoever updates the documents: the Undo address is removed.**
   `cart/restore/` is not in the report. Delete its row from the table in `docs/04_url_htmx_contract.md`.

Merging: no conflicts with `feature/kitchen_and_waiter` as of 21 December 2026. The merged code has not been tested. Run all tests after merging.
