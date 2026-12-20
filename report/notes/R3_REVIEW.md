# R3 independent review of the Round 3 fixes

**Scope**
- Document: `docx_work/Group8_Final_Report_revised.docx`, using the existing render `verify/final4/r.pdf` (138 pp).
- Pages were rendered at 110 dpi into `r3/REV/pg-NNN.png`. The embedded media were read at full resolution from `r3/REV/docx/word/media`.
- All 18 sequence diagrams, Fig 3.5, Fig 3.23, Fig 4.1b, Fig 4.1c, Fig 4.2 (in quadrants), Fig 4.4a/b, the ERD (in quadrants) and Figs 4.6, 4.7, 4.10a/b, 4.12 and 4.13 were viewed as images.
- Every operation message in the 18 PlantUML sources (`r3/SA`, `r3/SB/src`) was checked against the class section of §4.2 it targets.

**Not flagged (user decisions):** the old PlantUML sequence style, placeholders, course name, Zezar citation, salary and legal sources, US Letter paper, competitor names and simulated payment.

## Summary

| Severity | Count | Findings |
|---|---|---|
| Critical | 2 | F1 (Fig 3.20 truncated), F2 (blank page 137) |
| Major | 8 | F3–F10 |
| Minor | 17 | F11–F27 |

| Fix-list status (A1–A11, B12–B31) | Count |
|---|---|
| FIXED | 25 |
| PARTIAL | 6 (A9, B14, B15, B20*, B28, A10*) |
| OPEN | 0 |

\* B20 and A10 are fixed as specified, but each carries a regression. They are listed as PARTIAL.

## Top 10 fixes, in priority order

1. **F1:** Split Fig 3.20 (UC13) into 3.20a (Add/Edit) and 3.20b (Delete, Toggle category, Cancel), then re-render. The current PNG is cut at the PlantUML 4096 px limit. This also fixes its 3 pt text.
2. **F2:** Delete the empty page 137 (stray page or section break before References).
3. **F3:** Remove the Waiter "availability" concept everywhere. It contradicts "a Waiter may hold several tasks".
   - Remove is_available and setAvailable from M_StaffAccount and from staff_accounts.
   - Remove setAvailable(true) from Fig 3.17b.
   - Remove "Wait for waiter availability" and "Set waiter available again" from Fig 3.5.
   - Reword UC10 step 6, A1 and the postcondition, and the §3.3 serving rule.
4. **F4:** Make the waiter assignment one source of truth. Drop orders.assigned_waiter_id, M_Order.assigned_waiter_id, M_Order.assignWaiter() and the assignedWaiter association; the assignment lives in service_events.waiter_id. Set Fig 4.2 ServiceEvent→StaffAccount "waiter" multiplicity to 0..1.
5. **F5:** Fix the index `service_events(waiter_id, status)`: the table has no status column. Use `(waiter_id, served_at)`, and in §3.5 too.
6. **F6:** Remove the leftover Cashier "scope": searchHistory(filters, actorScope) in Fig 4.4b and §4.2.3.13, and findByFilters(filters, scope) in Fig 4.2 and §4.2.1.10. They contradict the full-history decision and Fig 3.19b.
7. **F7:** Fix messages sent to lifelines before their «create» in Figs 3.8, 3.11 and 3.12a, and fix the UC01 lock order.
8. **F8:** Add M_Payment.setStatus(status), or drop the message in Fig 3.12a (simplest is to «create» with Success and drop setStatus). Change the inner `opt` with an else operand to `alt`.
9. **F9:** Add invalidateMenuCache() to Fig 3.16 (UC09 step 5 and the business rule require it).
10. **F10:** Add the missing Fig 4.1b arrows: C_StaffController→M_Session and C_PreparationController→C_AssignmentService. Move M_KitchenQueue and M_SalesReport out of the "«entity» Model" heading.

## 1. Status of A1–A11 and B12–B31

| Item | Status | Page | Evidence and notes |
|---|---|---|---|
| A1 UC07 Reject recheck | FIXED | p45 Fig 3.14 | [reason provided] → findById → alt [status is Pending] setStatus(Rejected), saveReason, notifyRejection / [already changed (A3)] staleOperation. |
| A2 UC04 idempotency | FIXED (see F7) | p41 Fig 3.11 | findByRequestId → alt [duplicate] returns the current status; «create»(tableSessionId, requestId, total, timestamp, Pending); one-transaction note. Regression: findByRequestId targets the :Order lifeline before it is «create»d. |
| A3 cash→card updateMethod | FIXED (see F8) | p42 Fig 3.12a, p79 | opt [cash payment already exists] updateMethod, else «create». Regressions: the "opt" carries an else operand, and setStatus(Success) is sent to Payment, which has no setStatus. |
| A4 UC05 fetch and ownership | FIXED (see F12) | p42 | findById → status, deadline, tableSessionId; first guard is ownership. That guard is labelled "(A5)", but the spec has only A1–A4 (ownership is in A2). |
| A5 UC03 add opt, removeItem(cartItemId) | FIXED | p40 Fig 3.10, p74 | — |
| A6 refresh loops | FIXED | p44 Fig 3.13, p51 Fig 3.19a | The loop guard is [while status not Served, Rejected or Cancelled]; 3.19a has alt [refresh ok]/[fails]. |
| A7 UC14 | FIXED | p54 Fig 3.21 | isUsernameUnique(username, excludeStaffId), opt hashPassword, opt invalidateAll(staffId). Waiter reassignment on deactivation is not shown (F21). |
| A8 UC15 | FIXED | p55, p30–31 | loop(1,*), created_at, separate metrics, A2 rewritten. |
| A9 UC13 diagram | **PARTIAL** (F1) | p53 Fig 3.20 | findAll before the loop, exists() only in [menu item], isReferenced checks order_items and cart_items: all done. The image is truncated (2095×4096 px): the toggle-category branch ends after setActive "done" with no invalidateMenuCache, return, display or bottom frame, and the Cancel branch is missing. |
| A10 derived "/" and enumerations | FIXED (with F19) | p63 Fig 4.2, p67 | /total_amount, /subtotal, /priority_order; «enumeration» OrderStatus and PaymentStatus. order_items.subtotal is still a stored NOT NULL column (p116), which contradicts "derived". |
| A11 deployment / 4+1 | FIXED | p62 Fig 4.1c | Process-view paragraph present. Minor: the APScheduler box omits the "retry unassigned tasks" job that the text mentions. |
| B12 26.5 M | FIXED | p10 | ~26,500,000 VND/year. |
| B13 UC13 S1–S4 | FIXED | p27–29 | — |
| B14 solid display arrows | **PARTIAL** | Figs 3.8–3.22 | All actor-facing messages are solid. Dashed returns still carry operation-like labels: staleOperation(status) (3.14), cashPending(orderId, amount) (3.12a), ignoreUpdate(currentStatus) (3.15). Several arrows hold two operations: "showOrderId(), showStatus()" (3.11), "showEmptyCart() disableSubmit()" (3.10), "keepLastKnownList(), allowRetry()" (3.19a). |
| B15 UC10 step 6 | **PARTIAL** (F3) | p25 | served_at and the one transaction are stated, but the step adds "make the Waiter available", and the postcondition says "Waiter is available for new tasks". |
| B16 Fig 3.15 markReady guard | FIXED | p46 | — |
| B17 Fig 3.18 confirm inside guard | FIXED | p50 | Minor: the inner [else (already Paid, A3)] is unreachable inside the outer [found and payable]. |
| B18 Fig 3.9 | FIXED | p39 | — |
| B19 checkAvailability {available, price} | FIXED | p72, Figs 3.10/3.11 | — |
| B20 Fig 3.5 verify before Served | FIXED / regression (F3) | p35 | "Verify assigned waiter and Ready" was added, but the figure still has "Wait for waiter availability" and "Set waiter available again". |
| B21 daily_revenue | FIXED | Fig 4.2, Fig 3.22 | — |
| B22 cashier search box | FIXED | p124 Fig 4.10a | — |
| B23 "Bank card" | FIXED | p128 Fig 4.12 | Donut sums to 27,750,000, matching the KPI. |
| B24 keep-together of interface tables | FIXED | p129–133 | No table split. |
| B25 contact mock-up | FIXED | p120 Fig 4.6 | Also has "Table 07 Is In Use". |
| B26 15→18 mapping | FIXED | p128–129 | The mapping table has no caption or number (F25). |
| B27 orders.table_id | FIXED | p75, p114, p118 | — |
| B28 «service» restereotype | **PARTIAL** | p59, p62, p61 | Fig 4.2 is correct. However, p62 says "Figure 4.2 illustrates the 16 entity classes", and Fig 4.1b puts both classes under "«entity» Model". |
| B29 [1]–[11] cited | FIXED | p4–58 | Every citation maps to the correct reference. |
| B30 introduction | FIXED | p4–5 | — |
| B31 payback and limitations | FIXED | p11, p136 | — |

## 2. Findings

### Critical

**F1 – Fig 3.20 is truncated, and its text is about 3 pt (p53).**
- Evidence: `media/image19.png` is exactly 2095×4096, the PlantUML size limit. The source `r3/SB/src/uc13.puml` continues past setActive with invalidateMenuCache, refreshedMenu, showUpdatedMenu and a whole "Cancel (A3)" operand; none of these is rendered. The bottom of the outer alt frame and of the sd frame are missing.
- Legibility: the image is placed at 4.40 in (476 ppi), so its 22 px text prints at about 3.3 pt. Other sequence diagrams print at about 5–6 pt.
- The Cancel operand is labelled A3 in the source, but the spec has Cancel as A4.
- Fix: split the diagram into 3.20a (Add/Edit with validation) and 3.20b (Delete, Toggle category, Cancel A4). Alternatively, render with `-DPLANTUML_LIMIT_SIZE=8192`, but at this page size the text would still be tiny, so splitting is preferred. Update the captions and the §3.4 intro (which lists the a/b diagrams).

**F2 – Page 137 is blank apart from its page number.**
- Evidence: page 137 holds only "137"; the references start on p138.
- Fix: remove the extra page or section break after §5.2. A page-break-before on References is enough.

### Major

**F3 – A Waiter "availability" flag still exists and contradicts the multi-task rule.**
- Business rule (p17, p25 step 1, M_StaffAccount.findOnDutyWaiters): a Waiter may hold several tasks, and the one with the fewest open tasks is chosen.
- The flag is still used in many places:
  - M_StaffAccount.is_available and setAvailable(flag) (p68). The description says "Assignment itself does not clear it", so the flag is never false and has no meaning.
  - staff_accounts.is_available, "Indicates Waiter readiness for auto-assignment" (p111), and the p110 table list says "waiter availability".
  - Fig 3.17b sends setAvailable(true) to :StaffAccount.
  - Fig 3.5 has "Wait for waiter availability" and "Set waiter available again".
  - UC10 step 6 says "make the Waiter available". A1 says "when a Waiter becomes available"; the same A1 also repeats "the task stays Unassigned" twice. The postcondition says "Waiter is available for new tasks".
  - §3.3 serving rule (p31): "retrying when availability changes".
  - §4.1 (p60): "assign available waiters".
  - Fig 3.17a guard: [on-duty Waiter available].
- Fix:
  - Delete the attribute, the column and setAvailable.
  - Remove the setAvailable message (Fig 3.17b), the C_ServiceController→M_StaffAccount arrow in Fig 4.1b if nothing else uses it, and the matching nodes in Fig 3.5.
  - Change Fig 3.5 to [no Waiter on duty] → "Keep task Unassigned (retry on login)".
  - Reword UC10 step 6 as "Record served_at, set Served (one transaction)", A1 as "…assigned when a Waiter logs in", and the postcondition accordingly.

**F4 – The waiter assignment is stored twice.**
- Evidence:
  - orders.assigned_waiter_id (FK, nullable, p115, ERD), M_Order.assigned_waiter_id, M_Order.assignWaiter(orderId, waiterId) (p76) and the Fig 4.2 association "assignedWaiter".
  - Alongside these, service_events.waiter_id (nullable) and assignIfUnassigned, which every diagram uses.
  - No diagram calls Order.assignWaiter.
  - Fig 4.2 still shows ServiceEvent 0..* — 1 StaffAccount ("waiter"), but waiter_id is now nullable.
- Fix: drop the orders column, the attribute, the operation and the association; set the "waiter" end to 0..1. If the column is kept, document it as denormalised and say which operation updates it.

**F5 – Index on a column that does not exist (p118, p57).**
- Evidence: the index `service_events(waiter_id, status)` is listed in §4.3.2 (index 7) and in the NFR bullet on p57, but service_events has only service_event_id, order_id, waiter_id, assigned_at and served_at.
- Fix: use `service_events(waiter_id, served_at)` in both places. Optionally add `table_sessions(table_id, is_active)` for findActiveByTable.

**F6 – Cashier "scope" survives in Ch4.**
- Decision (p17 rule, p27 UC12 step 4, Fig 3.19b): the Cashier has full history, and searchHistory(filters) takes no scope.
- Leftovers:
  - C_HistoryController.searchHistory(filters, actorScope) (Fig 4.4b, §4.2.3.13 p106), and its description "Executes scoped … searches".
  - M_Order.findByFilters(filters, scope), "within the actor scope" (Fig 4.2, p76).
  - V_HistoryPage.noDisclosure, "out-of-scope records" (p94).
- Fix: remove the scope parameters, make the A3 check purely role-based (Cashier/Manager), and reword the descriptions.

**F7 – Messages sent to lifelines before their «create», and the UC01 lock order.**
- Fig 3.8 (p38): findActiveByTable(tableId) and acquireLock(deviceToken) are sent to the :TableSession lifeline, whose head is only drawn later at «create» in [no session yet]. The lock is acquired before the session exists. This contradicts UC01 step 3 ("If none exists, create it and acquire the table lock") and M_TableSession.create(tableId, deviceToken) ("the creating device acquires the table lock").
- Fig 3.11 (p41): findByRequestId(requestId) is sent to :Order, which is «create»d later.
- Fig 3.12a (p42): updateMethod(method) and setStatus(Success) go to a :Payment created only in the Cash operand (or later in the same opt).
- Fix:
  - Give the finder calls a lifeline that exists from the top (e.g. an `Order` class-level lifeline, or `:Order` drawn at the top and the new object named `newOrder:Order`).
  - In 3.8: alt [session exists] → acquireLock(deviceToken) / [no session] → «create»(tableId, deviceToken), which takes the lock.

**F8 – Payment status change has no matching operation (Fig 3.12a vs M_Payment).**
- Evidence:
  - Fig 3.12a sends setStatus(Success) to :Payment; M_Payment (p79, Fig 4.2) has no setStatus.
  - The [no payment yet] branch already «create»s with status = Success, so the message is redundant there.
  - The inner fragment is labelled `opt` but has an else operand ([no payment yet]).
- Fix: change `opt` to `alt`. Either add a markSuccess() operation to M_Payment, or let updateMethod(method) also set Success and paid_at, then remove setStatus. Also add V_PaymentPage.denyDisclosure() (used in Fig 3.12a but absent from §4.2.2.9).

**F9 – UC09 misses the cache invalidation (Fig 3.16, p47).**
- Evidence: UC09 step 5 and the business rule (p17) require "invalidate the cached menu" when the Kitchen changes availability. The diagram goes from saveStatus straight to refreshedMenu. C_MenuController.invalidateMenuCache's description says "called after every menu save and availability change".
- Fix: add `MenuController -> MenuController : invalidateMenuCache()` after saveStatus.

**F10 – Fig 4.1b is incomplete and mis-stereotypes two classes (p61).**
- Evidence:
  - The text says the arrows are "taken from the messages of the Chapter 3 sequence diagrams".
  - Missing: C_StaffController→M_Session (invalidateAll, Fig 3.21) and C_PreparationController→C_AssignmentService (assignWaiter, Fig 3.15).
  - C_AssignmentService→M_Order is drawn, but no diagram sends a message from the service to Order.
  - M_KitchenQueue and M_SalesReport sit under "«entity» Model", though they are now «service».
- Fix: redraw these arrows and put the column header as "Model" with the stereotype on each class.

### Minor

| ID | Page | Issue | Fix |
|---|---|---|---|
| F11 | p102 vs p50 | C_PaymentController.recheckPayable(orderId, sessionId) is private. Fig 3.18 (Cashier) calls recheckPayable() and has no session; Fig 3.12a no longer uses it. | Make it recheckPayable(order) (status + deadline only) and call it in both diagrams. |
| F12 | p42 vs p21 | Fig 3.12a guard "(A5)", but the spec has A1–A4 and the ownership case is the first half of A2. | Split UC05 A2 into A2 (ownership) and A5 (not payable), or relabel the guard A2. |
| F13 | p98, Fig 4.4a vs p71 | C_SessionController.releaseExpiredLocks()/purgeContactData() vs M_TableSession.releaseIdleLocks(timeoutMinutes)/purgeContactInfo(retentionDays). No diagram calls releaseLock() at Paid+Served. | Say which controller method calls which entity method. Optionally add an opt releaseLock() to Fig 3.17b after Served. |
| F14 | p106–107, Fig 4.4b vs Fig 3.22 | aggregateRevenue(payments), countOrdersByStatus(), sumItemQuantities(orderItems) vs computeRevenue(payments), countOrdersByStatus(orders), sumItemQuantities(orders). | Unify the names and parameters. |
| F15 | Fig 3.17a vs p17 | "Unassigned task is shown to every Waiter who logs in", but the poll uses findOpenTasks(waiterId), described as "the Unassigned tasks when no Waiter is on duty". If a Waiter is logged in, nobody can be "not on duty". | State that the login of the first Waiter triggers retryWhenAvailable()/assignment. Simplify the findOpenTasks wording. |
| F16 | p17, p97 vs Fig 3.8 | Manager-only contact data has no realisation: no class operation or UI field shows customer_name/phone to the Manager (V_HistoryDetailView, UC12 step 8). saveContactInfo has no entity call in Fig 3.8. | Add "contact details (Manager only)" to UC12 step 8 / V_HistoryDetailView, and a TableSession.saveContact(name, phone) message. |
| F17 | p63 Fig 4.2 | Cart ◆ CartItem multiplicity is 1..*, but an empty cart is valid (UC03 A2). | Use 0..*. |
| F18 | Figs 3.11, 3.22 | :KitchenQueue and :SalesReport are drawn with the entity icon although they are «service». SalesReport has create(...) without «create». | Use a control/participant icon, or add a note. |
| F19 | p116 | order_items.subtotal is a stored NOT NULL column while M_OrderItem has /subtotal (derived). | Drop the column, or state it is a cached copy. |
| F20 | p31, p60 | "Serving rule … retrying when availability changes", "assign available waiters". | Reword as part of F3. |
| F21 | Fig 3.21, UC14 A3 | Deactivating a Waiter should trigger reassignOpenTasks (UC10 A4), but this is not shown or mentioned in UC14. | Add opt [deactivated Waiter] → AssignmentService.reassignOpenTasks(staffId). |
| F22 | p57 vs p62 | NFR: Kitchen and status pages poll every 5–10 s. The process view says "HTMX order-status refresh and the Waiter task list every 5 seconds". Fig 4.1c labels "5 s polling" for all browsers. | Align on one statement (Waiter 5 s; others 5–10 s). |
| F23 | p15 | CASE tools: "draw.io for activity, sequence, and class diagrams; MySQL Workbench for the ER diagram". The figures are PlantUML (sequence) and Astah-style Python renders. | Name the tools actually used. |
| F24 | p56 Fig 3.23 | The initial transition carries a trigger and guard ("submitOrder [valid cart]"); the text says "final pseudostate" (a final state is not a pseudostate). | Move submitOrder to the text or drop the guard; say "final state". |
| F25 | p128 | The 15→18 mapping table has no caption or number, and Fig 4.13 has no "Table in use" screen (R2-28). | Add a caption; add the Table-in-use state to Fig 4.13 ([locked by another phone]). |
| F26 | p16 | The Fig 3.1 caption is broken: "Figure" sits at the right of the image line and "3.1 General use case…" on the next line. | Put the caption in its own paragraph, or shrink the image to 6.3 in. |
| F27 | p119, p60 | Page 119 is 87% empty (only the §4.4 intro, then a page break before 4.4.1.1 with Fig 4.6). Page 60 is about 75% empty (it precedes the full-page Fig 4.1b, which is acceptable). | Shrink Fig 4.6 to about 7.2 in tall so that heading 4.4.1.1 and the figure start on p119. |

## 3. Cross-chapter consistency checks that passed

- **Present in Ch3 diagrams, Fig 4.2/4.4 and the §4.2 tables with matching signatures:** startSession(tableId, deviceToken), findActiveByTable, acquireLock, createUnassigned, assignIfUnassigned(orderId, waiterId), findOpenTasks(waiterId), findOnDutyWaiters, getAssignedTasks(waiterId), updateMethod(method), findByRequestId, removeItem(cartItemId) (View/Controller/Model), isUsernameUnique(username, excludeStaffId), invalidateAll(staffId), invalidateMenuCache, checkAvailability → {available, price}.
- **Automated check:** every message in the 18 PlantUML sources exists in the receiver's §4.2 table, except M_Payment.setStatus (F8), V_PaymentPage.denyDisclosure (F8) and C_ReportController.computeRevenue (F14).
- **Business rules consistent across chapters:**
  - T = 10 min (configurable 5–10), payable while now < deadline: p17, p21, p75, Fig 3.12a, UI 4.7 and 4.10a timers.
  - 15-min lock release, 7-day retention and Manager-only contact: p17, p18, p58, p70, p112, p118, Fig 4.6.
  - Reports by created_at, Success-only revenue: p17, p30, p75, Fig 3.22.
  - Waiter polling every 5 s: p17, p25, p60, p105, Fig 3.17a, Fig 3.5.
  - Cash/E-wallet/Bank card everywhere.
  - No leftover "one task per waiter" wording; the remaining contradiction is the availability flag (F3).
- **DB, ERD and classes agree on:** locked_by and last_activity (nullable/default), UNIQUE request_id, nullable service_events.waiter_id and assigned_at, nullable paid_at, the 17 FKs and payments UNIQUE(order_id).
- **TOC and numbering:** all 54 TOC entries match the heading pages. Figure numbering runs 3.1–3.23 and 4.1a–4.14 in sequence, with a/b pairs captioned. The citations map to the correct references.
