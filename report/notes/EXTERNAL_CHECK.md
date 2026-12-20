# External reviews checked against the current report

**What was checked**
- Document: `docx_work/Group8_Final_Report_revised.docx`, rendered as `verify/final3/…pdf` (124 pp).
- The 18 sequence diagrams were checked against their PlantUML sources in `fix_round/SQ1`, `fix_round/SQ2`. I spot-checked the embedded images (UC07 Fig 3.14) and they match those sources.
- I viewed these figures at readable resolution: 3.5, 3.14, 4.1b, 4.5, 4.6, 4.7, 4.8, 4.9a/b, 4.10a/b, 4.11a, 4.12, 4.14.
- Figure numbers below refer to the current document.

**Statuses**
- FIXED
- PARTIAL
- OPEN (still open)
- N/A (the reviewer was wrong, or the item no longer exists)
- USER (decided by the user)

## Review 1: Group8_Report_Review.md (sections 1–8, split into 60 findings)

| id | status | where now | evidence |
|---|---|---|---|
| 1.1a Fig 4.8 "UC01: Login" | FIXED | p.109 | The login screen carries no UC label. |
| 1.1b Fig 4.10 UC07/UC13 | FIXED | p.111–112 | Labels now read "Cash verification (UC11)" and "Orders & transactions (UC12)". |
| 1.1c Fig 4.11 UC11/UC12 | FIXED | p.113–114 | Labels now read "Menu items (UC13)" and "Categories (UC13)". |
| 1.1d Fig 4.13 labels shifted | FIXED | p.121 | Redrawn with V_ class names and no UC numbers. |
| 1.1e Fig 4.14 labels | FIXED | p.122 | Redrawn per role with V_ class names. |
| 1.1f ERD legend UC refs | FIXED | p.97 Fig 4.5 | Legend cites UC04 A3, UC13 A2, UC14 A3, UC05 A3. |
| 1.2 References / stray punctuation | FIXED; rest USER | p.124, p.9 | References added (11 entries). "Vietnam ." and "domain) ;" are gone. The Zezar entry and the salary, price and law sources are user-decided. New observation: no [n] is cited anywhere in the body. |
| 1.3 Order state machine | FIXED | p.53 Fig 3.23 | It sits under §3.4 without a heading of its own. A Payment state machine was not added (optional). |
| 1.4a FK attributes → associations | PARTIAL | p.60 Fig 4.2 | Associations and multiplicities are drawn, but FK attributes (e.g. M_Order.table_id) are still listed as attributes. |
| 1.4b composition | FIXED | Fig 4.2 | Cart◆CartItem and Order◆OrderItem. |
| 1.4c derived "/" attributes | OPEN | Fig 4.2 | Still plain "total_amount" and "priority_order". L05 l.151–152 says "Derived properties must have a slash". |
| 1.4d enumeration for status | OPEN | Fig 4.2, §4.2.1 | Still "status : String". L05 l.123/138 covers enumerations. |
| 1.4e package dependencies | FIXED | p.56–58 Fig 4.1a/4.1b | — |
| 1.5 4+1 views / deployment diagram | OPEN | §4.1 | No deployment, component or process view. L07 l.112–118 covers the 4+1 model and the deployment view. |
| 2.1 UC13 step 4 mixes Add/Edit/Delete | OPEN | p.25 | Unchanged. |
| 2.2 category deletion rule | PARTIAL | Fig 3.20, Fig 4.11a | The sequence diagram and UI have "deactivate category (hides its items)". The UC13 spec says nothing about it. |
| 2.3 undo soft delete | PARTIAL | Fig 4.11a | The UI has "Activate" for categories and a status filter. The spec and items have no reactivation flow. |
| 2.4 per-object validation, image_url | OPEN | p.25 step 6/A1 | Still "positive price and category reference" for every object. image_url never appears. |
| 2.5 UC13/UC09 overlap | FIXED | p.26, §2.2.2 | The postcondition sends availability switching to UC09. "Manager or Kitchen" is gone. |
| 2.6 alt flows: branch/return step | PARTIAL | Ch 3.2 | Only UC05 and UC11 A1 name a step. |
| 2.7 Fig 3.20 findByCategory without a category | PARTIAL | p.50 | Now "loop for each category". However, Category.findAll() is called after the loop, so the categoryId is still unknown. M_MenuItem.findAll() was not added. |
| 2.8 Fig 3.20 category delete missing | PARTIAL | p.50 | A toggle-category branch was added. There is no delete branch. |
| 2.9 exists(categoryId) on category save | OPEN | p.50 | Still called before the item/category alt. |
| 3.1 no include/extend | N/A | — | L04 l.380 presents them as an optional tool for long specs. The suggested one-line rationale was not added (optional). |
| 3.2 UC10 vs §3.1 (system-initiated) | PARTIAL | p.16, p.22 | §3.1 now says the automation is specified inside UC10, and the activation event adds "or Waiter opens". Steps 1–2 are still System. |
| 3.3 no Tables/QR use case | OPEN | §3.1, M_Table.generateQRCode | No use case exists and no "tables are seeded" statement. |
| 3.4 Manager inherits Cashier in the UI | FIXED | Fig 4.14, 4.11a sidebar | — |
| 3.5 waiter one-at-a-time vs UI | FIXED | Fig 4.10b | One order shown. is_available still applies to all staff (minor). |
| 4.1 lifeline vs class names | FIXED | §3.4 intro p.34 | The intro explains that the V_/C_/M_ prefixes are omitted. |
| 4.2 dashed "return" arrows carrying operation names | OPEN | e.g. Fig 3.8 displayMenu(table), 3.12a notifyPaid() | L06 l.749 says a return is "the name of the result returned to the sender". |
| 4.3 «create» lifeline position | FIXED | Figs 3.8, 3.10, 3.11, 3.12a, 3.17a | — |
| 4.4 UC05 recheckPayable(deadline) never reads the status | OPEN | p.39 Fig 3.12a | Still a self-call with no Order lookup. UC11 does fetch the order first. |
| 4.5 signature () vs Input column | FIXED | §4.2 tables | One leftover: V_ServiceTaskPage.showErrorMessage() has no parameter. |
| 4.6 multi-actor / SRP classes | PARTIAL | §4.2.2.18 | V_ItemAvailabilityPage was split out. V_CartPage (~15 operations) and C_PaymentController (pay, cash, expiry) are unchanged, and the trade-off is not stated. |
| 4.7 KitchenQueue/SalesReport stereotyped «entity» | PARTIAL | §4.2.1.12, Fig 4.2 | Described as derived and not stored, and drawn with «use». They are still «entity», and the queue still has enqueue() and remove(). |
| 4.8 per-use-case class diagrams | OPEN (optional) | — | L06 l.201: "Create a class diagram for the use case". |
| 5.1 paid_at NN vs NULL | FIXED | Fig 4.5, p.105 | — |
| 5.2 missing FK lines | FIXED | Fig 4.5 | — |
| 5.3 updated_at columns missing | FIXED | Fig 4.5 | — |
| 5.4 service_events 1:1 | FIXED | Fig 4.5 | FK,UQ with optional-parent notation. |
| 5.5 orders.table_id redundant / "normalized" | OPEN | p.98, p.123 | Still "14 normalized tables" with no justification. |
| 6.1 UC numbers in UI | FIXED | see 1.1 | — |
| 6.2 Fig 4.10 overlap | FIXED | Fig 4.10a | Re-shot; no overlap. |
| 6.3 Fig 4.12 title cut | FIXED | p.116 | — |
| 6.4 missing screens | PARTIAL | Figs 4.6–4.10 | Notes edit, availability tab, cash path and back-to-menu are present. There is no name/phone entry screen (UC01 step 4). |
| 6.5 Table 4.1 / UI count vs View classes | PARTIAL | p.116 | The Table 4.1 reference is fixed. The text says "all 15 user interfaces" against 18 View classes, with no mapping. |
| 6.6 mockup resolution | FIXED | media | 3000 px wide. |
| 7.1 purpose/scope of the document | OPEN | §1 | — |
| 7.2 AS-IS process | OPEN | §1.1 | — |
| 7.3 concrete problems / citation in 1.1 | OPEN | p.4 | Still general claims. The Zezar citation is only in §2.1. |
| 7.4 report-structure paragraph | OPEN | §1 | — |
| 7.5 repetition ("Key challenges", last sentence of 1.2) | OPEN | p.4 | Unchanged. |
| 8.1 placeholders | USER | p.1, §2.4.3 | — |
| 8.2 TOC refresh | FIXED | p.2–3 | 0 mismatches. |
| 8.3 economic conclusion ignores the 420M dev cost | OPEN | p.10 | Not addressed in the conclusion. |
| 8.4 26.8M/year arithmetic | OPEN | p.9 | (209,000 + 2,000,000) × 12 = 26,508,000, but the table still shows ~26,800,000. |
| 8.5 named competitors | PARTIAL | p.11 | The Competitive Landscape paragraph names no product and gives no prices. |
| 8.6 §3.4 intro | FIXED | p.34 | — |
| 8.7 UC08 "AI-generated" alt text | FIXED | docx descr | Phrase removed. The UC08 and AD alt texts are still long auto-style descriptions (cosmetic). |
| 8.8 §5.1 overclaims | PARTIAL | p.123 | "blueprint" became "design", but the section still says "verified … feasibility" and "complete design ready", and has no limitations sentence. |

**Review 1 totals (60):**

| Status | Count |
|---|---|
| FIXED | 27 |
| PARTIAL | 13 |
| OPEN | 18 |
| N/A | 1 |
| USER | 1 |

Item 1.2 is counted as FIXED; its user-decided remainder is not counted.

## Review 2: Group8_Supplementary_Review_EN.md (44 findings)

| # | status | where now | evidence |
|---|---|---|---|
| 01 AD01 fork/final | FIXED | p.29 Fig 3.2 | A join is followed by a single final node. |
| 02 UC07 Reject has no Pending recheck | OPEN | p.42 Fig 3.14 | The Reject branch is validateReason → setStatus(Rejected) with no findById/status alt. Only Confirm rechecks. |
| 03 Notification → Customer | FIXED | Fig 3.14 | No Customer lifeline; notifyRejection(reason) is used. |
| 04 UC11 break exits only the search alt | PARTIAL | p.47 Fig 3.18 | confirmCashReceived is still reachable after the break. Safety now comes from recheckPayable and the alt that follows. The guard should sit before the confirm message. |
| 05 overlapping guards, no priority | PARTIAL | Figs 3.12a, 3.17b, 3.18 | Fig 3.17b is ordered (not assigned → already Served → assigned & Ready). In Fig 3.18, [deadline elapsed] and [already Paid] can overlap. No diagram uses [else]. |
| 06 cash→card creates a 2nd Payment | OPEN | Fig 3.12a, M_Payment | Both the Cash and non-cash branches «create» a Payment. There is no update-method operation, which conflicts with UNIQUE(order_id). |
| 07 UC04 duplicate always returns "Pending"; create() lacks request_id/table_session_id | OPEN | p.38 Fig 3.11, M_Order.create(table,total,timestamp,status) | Unchanged. |
| 08 UC05 ownership check | OPEN | Fig 3.12a | No session or access-scope check (UC06 has one). |
| 09 UC08 resume Preparing | PARTIAL | p.43 Fig 3.15 | The nested alt [Paid]/[Preparing] was added. markReady has no per-click [Preparing] check. |
| 10 ServiceEvent created at assignment vs delivery | PARTIAL | Figs 3.17a/b vs UC10 step 6 | The diagrams create it at assignment (assignedAt) and markServed at delivery. The spec step 6 still says "Record a ServiceEvent", and the single transaction is not stated. |
| 11 assignment race | OPEN | Fig 3.17a, §4.2.3.10 | No reservation or transaction rule. |
| 12 cart_items still reference a deleted item | OPEN | UC13 A2, Fig 3.20 | Only isReferencedByOrders() is checked. |
| 13 UC15 A2 zeroes everything | OPEN | p.27 A2, Fig 3.22 | "no records → zeroTotals" is unchanged. |
| 14 UC01 session / contact order | FIXED | p.35 Fig 3.8 | Resume or create, then opt contact → saveContactInfo. |
| 15 unselected categoryId | PARTIAL | Fig 3.16 (fixed), Fig 3.9 (open) | UC09 loops over categories. UC02 still calls chooseCategory → getMenuItems(categoryId). |
| 16 UC03 add mandatory; removal needs a positive qty | OPEN | p.37 Fig 3.10 | The add block is unconditional. removeItem goes through updateCart under [valid positive quantity]. |
| 17 cart line identity | OPEN | Fig 3.10, M_Cart.updateItem(itemId…) | Still keyed by itemId. |
| 18 checkAvailability return type | PARTIAL | Figs 3.10/3.11 vs Fig 4.2 | UC04 now calls it per item in a loop. The class still returns Boolean while the diagrams return "available, price". There is no price comparison. |
| 19 UC06 refresh loop | OPEN | p.41 Fig 3.13 | The refresh does not re-verify scope, does not stop at final states, and does not show the rejection reason within the loop. |
| 20 Payment 0..1 | FIXED | Fig 4.2 (1–0..1), Fig 4.5, Fig 4.10a "—" | — |
| 21 AD04 fork / UC10 checks | PARTIAL | p.32 Fig 3.5 | The fork is removed and the statuses are in the System lane. There is no assigned-waiter/status check before "Save Served". |
| 22 UC12 part 1 opt → alt | OPEN | p.48 Fig 3.19a | Still updateStatusDisplay followed by opt [refresh fails]. |
| 23 Cashier access scope | OPEN (decision) | §3.1 p.14 | Still listed as "to be confirmed". |
| 24 UC14 uniqueness on edit / keep hash | OPEN | p.51 Fig 3.21 | isUsernameUnique(username) with no id exclusion. The password is always hashed. |
| 25 deactivation invalidates sessions | OPEN | UC14 A3, M_Session | — |
| 26 UC15 loop skips the first request | OPEN | p.52 Fig 3.22 | The loop guard is "Manager selects another period". |
| 27 daily_revenue missing | OPEN | M_SalesReport, Fig 4.12 | The UI shows daily bars; the class has no daily series. |
| 28 second phone / session end | PARTIAL (decision) | §4.2.3.2 sessionTimeout | An idle timeout attribute exists. There is no multi-device rule. |
| 29 who uses the phone number | OPEN (decision) | §2.2.2, §2.3.4 | No staff screen or retention rule. |
| 30 T undefined; tolerance after the deadline | PARTIAL | p.15, Fig 4.7 shows 10 min | The text says only "configured deadline T". The now ≥ deadline rule is not stated. |
| 31 on-duty waiters / reassignment | OPEN (decision) | UC10 | — |
| 32 report date / revenue semantics | OPEN (decision) | §4.2.3.14 | No created_at vs paid_at rule. |
| 33 menu cache invalidation | OPEN | C_MenuController.menuCache | No invalidation rule. |
| 34 MoSCoW: tracking Must vs preparation Should | OPEN (decision) | p.12 | Unchanged. |
| 35 vague NFR / indexes | PARTIAL | p.54 | Has 30–50 tables, 150 sessions and 95% within 2 s. "normal load" remains, and no indexes are listed. |
| 36 tech in UC14/15 | FIXED | p.26–27 | — |
| 37 service pushes to the waiter screen directly | OPEN (decision) | Fig 3.17a, Fig 4.1b | AssignmentService ->> ServiceTaskPage. There is no polling via getAssignedTasks(). |
| 38 per-part captions 3.17/3.19 | FIXED | p.45–49 | — |
| 39 Coffee filter shows other categories | FIXED | Fig 4.6 | Now a Smoothies filter with correct items. 4.11a uses "All Categories". |
| 40 ORD-1042 inconsistency / queue count | FIXED | Figs 4.7, 4.9a, 4.10a | #1052 · T-07 · 174,000 is consistent. Queue (3) shows 3 tickets. |
| 41 ORD-1041 status conflict; search controls | PARTIAL | Fig 4.10a | The conflict is gone and the UC12 filters are present. The Cash Verification screen has no search by table/order ID (UC11 step 3/A1). |
| 42 Fig 4.12 chart scale and names | FIXED | p.116 | 7 dated bars with a VND axis; consistent top item. New: the donut says "Card", not "Bank card". |
| 43 screen flows | FIXED | Figs 4.13/4.14 | Tracking starts at Pending, and the staff tabs are connected. |
| 44 mid-word wraps / spec rows split | PARTIAL | §4.2–4.4 | The column wraps are fixed. Interface specs still break across pages: the Staff Login spec spans pp.117–118, and the Cashier panel's "Complexity" row is alone at the top of p.119. |

**Review 2 totals (44):**

| Status | Count |
|---|---|
| FIXED | 10 |
| PARTIAL | 12 |
| OPEN | 22 |
| N/A | 0 |
| USER | 0 |

Of the 22 OPEN items, 7 need a business decision: 23, 29, 31, 32, 34, 37 and 33. Item 28 (PARTIAL) is also a decision.

## Prioritised list of OPEN and PARTIAL items, with concrete fixes

### A. Major (correctness or lecture compliance; mostly mechanical)
1. **R2-02 UC07 Reject recheck (Fig 3.14).** In the Reject branch, call findById and add alt [status is Pending] → setStatus(Rejected) + saveReason, and else → staleOperation (A3).
2. **R2-07 UC04 idempotency and create() (Fig 3.11, M_Order).**
   - Change the signature to create(tableSessionId, requestId, total, timestamp, Pending).
   - Make the duplicate branch call findByRequestId(requestId) and return the current status, not "Pending".
   - Add a note that the order, its items and cart.clear() are saved in one transaction.
3. **R2-06 cash→card double Payment (Fig 3.12a, M_Payment).** In the non-cash branch, add opt [Cash payment exists] → Payment.updateMethod(method) instead of «create». Add updateMethod() to the table and to Fig 4.2.
4. **R1-4.4 / R2-08 UC05 (Fig 3.12a).** Replace recheckPayable(deadline) with a fetch: Order.findById → status, deadline, sessionId. Add [order belongs to session] as the first guard.
5. **R2-16/17 UC03 (Fig 3.10).**
   - Wrap the add block in opt [customer adds an item].
   - Make removeItem a separate branch: removeItem(cartItemId) → Cart.removeItem → opt [cart empty].
   - Key edits by cartItemId and update M_Cart.updateItem/removeItem accordingly.
6. **R2-19 / R2-22 refresh loops (Figs 3.13, 3.19a).**
   - Put getOrderStatus(orderId, scope) inside the loop and set the loop guard to [status not Served/Rejected/Cancelled].
   - In Fig 3.19a, replace "update + opt fail" with alt [refresh ok] update / [fails] keepLastKnownList.
7. **R2-24/25 UC14 (Fig 3.21).**
   - Use isUsernameUnique(username, excludeStaffId).
   - Add opt [new password entered] → hashPassword.
   - On deactivation or a role change, call Session.invalidateAll(staffId) and add that operation to M_Session.
8. **R2-26 / R2-13 UC15 (Fig 3.22, A2).**
   - Change the loop to loop(1,*) [another period requested].
   - Rewrite A2 as "each metric computed separately; revenue 0 when no Success payments".
9. **R2-12 / R1-2.9 UC13 (Fig 3.20).**
   - Delete: isReferenced() should check both order_items and cart_items.
   - Call exists(categoryId) only inside the [menu item] branch.
   - Move Category.findAll() before the loop.
10. **R1-1.4c/d Fig 4.2.** Prefix derived attributes with "/" (/total_amount, /subtotal, /priority_order) and add «enumeration» OrderStatus/PaymentStatus types (L05).
11. **R1-1.5 Architecture.** Add a deployment diagram (browser → HTTPS → VPS [Gunicorn+Django, APScheduler process] → MySQL) with 2–3 sentences on the process view (L07 4+1).

### B. Minor (mechanical)
12. **R1-8.4** Change the yearly total to ~26,500,000 VND (or add the hardware line it was meant to include).
13. **R1-2.1/2.4 UC13 spec.** Split it into S1 Add item, S2 Edit item, S3 Delete/Deactivate item, S4 Add/Edit/Deactivate category. Give separate validation rules for items (name, price > 0, category exists, optional image) and categories (unique name).
14. **R1-4.2** For messages to actors, draw them as solid arrows (or boundary self-calls) for display operations, and keep dashed arrows for returned data only (L06 l.749).
15. **R2-10** Change UC10 step 6 to "Record served_at on the assignment's ServiceEvent, set Served and make the Waiter available (one transaction)".
16. **R2-09 Fig 3.15** Put markReady under alt [status is Preparing] … else ignoreUpdate.
17. **R2-04 Fig 3.18** Move confirmCashReceived into the [order is in the list] / [found & payable] operand.
18. **R2-15 Fig 3.9** Make chooseCategory an opt. The default load calls getMenuItems() for all active items, grouped.
19. **R2-18** M_MenuItem.checkAvailability(itemId) should return {available, price}.
20. **R2-21 Fig 3.5** Add "Verify assigned waiter and Ready" before "Save Served".
21. **R2-27** Add daily_revenue : Dictionary<Date, Decimal> to M_SalesReport.
22. **R2-41** Add a search box (table / order ID) to the Cash Verification mockup.
23. **R2-42 Fig 4.12** Relabel "Card" as "Bank card".
24. **R2-44** Set keep-with-next / keep-together on the 4.4.2 interface tables.
25. **R1-6.4** Add the name/phone entry mockup.
26. **R1-6.5** State how the 15 interfaces map to the 18 View classes.
27. **R1-5.5** Justify orders.table_id as a denormalised read shortcut, or drop it.
28. **R1-4.7** Restereotype M_KitchenQueue and M_SalesReport, or drop enqueue/remove.
29. **R1-1.2** Cite [1]–[11] in the text.
30. **R1-7.x Introduction.**
    - Add a purpose/scope paragraph, an AS-IS paragraph and a "structure of this report" paragraph.
    - Remove the duplicated last sentence of §1.2.
31. **R1-8.3/8.8** Add a payback remark that treats the 420M as a notional cost, and a limitations sentence in §5.1.

### C. Need the students' decision (business or design rules, not mechanical)
- **R2-23** Cashier history access scope.
- **R2-28** Multi-device sessions per table and session end.
- **R2-29** Who sees the customer phone number, and how long it is retained.
- **R2-30** The value of T, and the now ≥ deadline rule.
- **R2-31** On-duty waiters and reassignment.
- **R2-11** The assignment concurrency rule.
- **R2-32** Report date basis (paid_at vs created_at).
- **R2-33** Menu cache invalidation and refresh interval.
- **R2-34** MoSCoW minimum tracking.
- **R2-35** Concrete load and index targets.
- **R2-37** Push vs polling for waiter tasks.
- **R1-3.3** A Tables/QR use case, or a "seeded by developers" statement.
- **R1-3.2** Whether UC10 starts with the Waiter.
- **R1-4.6** SRP splits of V_CartPage and C_PaymentController.
- **R1-4.8** Per-use-case class diagrams (optional).
- **R1-8.5** Naming real competitors.
