# Round 3 – business decisions (user answers + defaults chosen by lead)

Source of fix specs: /home/user/report_extract/review/EXTERNAL_CHECK.md (section "Prioritised list", items A1–A11, B12–B31).

| Ref | Decision to write into the report |
|---|---|
| R2-23 Cashier scope | Cashier may view the full order/payment history (all dates, all tables). Scope is a per-business policy; this system grants full read access. |
| R2-28 multi-device per table | The first phone that opens a table session acquires a **table lock** (TableSession.lockedBy = device/session token). Other phones scanning the same QR while the lock is held see "Table in use – please order from the first phone or ask staff". The lock is released when the order is Paid and Served, or automatically after **15 minutes of inactivity** (sessionTimeout). |
| R2-29 phone number | Optional customer name/phone are visible only to the Manager (order detail) and are deleted/anonymised automatically **7 days** after the order, kept only to handle complaints or contact the customer if there is a problem. |
| R2-30 deadline T | T = **10 minutes** after order confirmation (configurable 5–10 min). The order is payable while now < deadline; at now ≥ deadline it expires. |
| R2-31 waiter assignment | Auto-assign only among on-duty waiters (is_active and currently logged in), choosing the one with the fewest open tasks. If a waiter logs out or is deactivated while holding tasks, those tasks return to Unassigned and are re-assigned. If no waiter is on duty the task stays Unassigned and is shown to every waiter who logs in. |
| R2-11 assignment race | Assignment is one DB transaction with a conditional update: assign only if the task is still Unassigned (SELECT … FOR UPDATE / UPDATE … WHERE waiter_id IS NULL). The loser retries with the next waiter. |
| R2-32 report date | Reports group by orders.created_at; revenue counts only Success payments. |
| R2-33 menu cache | C_MenuController.menuCache is invalidated immediately whenever the Manager saves a menu item/category or Kitchen changes availability; a 60-second expiry is the safety net. |
| R2-34 MoSCoW | Order tracking = Must; kitchen preparation status updates (Preparing/Ready) promoted to Must too, since tracking depends on them. Auto-refresh of the tracking page = Should. |
| R2-35 load / indexes | Target: 50 tables, 150 concurrent customer sessions, 95% of requests < 2 s, peak 300 requests/minute. Replace "normal load" with these numbers. Indexes: orders(status, created_at), orders(table_session_id), UNIQUE orders(request_id), order_items(order_id), cart_items(cart_id), payments UNIQUE(order_id), service_events(waiter_id, status), sessions(staff_id). |
| R2-37 push vs polling | **Polling**: V_ServiceTaskPage calls C_ServiceController.getAssignedTasks() every 5 s (HTMX hx-trigger="every 5s"). AssignmentService must not message the View directly. |
| R1-3.3 Tables/QR UC | No new use case. State: tables and their QR codes are seeded by the developers/administrator at installation; managing them is out of scope. |
| R1-3.2 UC10 start | Keep current structure (system assigns, Waiter is primary actor). No change beyond R2-10 step 6. |
| R1-4.6 SRP split | Do not split. Add one sentence in §4.2 stating the trade-off (kept as single classes for a small system; candidates for splitting later). |
| R1-8.5 competitors | Do not name competitors. Leave. |
| Payment methods | Cash / E-wallet (simulated) / Bank card (simulated). Cashier only waits for cash. |

## R5 (user, 2026-12-21)
- C01 table lock: idle timeout 2 hours (was 15 min). No automatic release on Paid+Served. The Cashier (Manager inherits) releases the table manually with "Release table" on Orders & Transactions (UC12) once the customer has paid / left. 2 h expiry is the safety net.
