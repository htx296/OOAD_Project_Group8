# R6 review - QR Code Cafe Ordering System (Chapters 3-5)

Report reviewed: `verify/final8/r.pdf` (139 pages). "p.N" in a location is the report page. For lecture citations "p.N" is the PDF page of the lecture file (in some decks the printed slide number is one or two higher). "Fixed rule" means a team business rule listed in PROMPT.md.

## 1. Summary

| Severity | Chapter 3 only | Chapter 4 only | Across Chapters 3 and 4 | Chapter 5 | Total |
|---|---|---|---|---|---|
| Critical | 1 | 0 | 2 | 0 | 3 |
| Major | 3 | 7 | 9 | 0 | 19 |
| Minor | 5 | 16 | 7 | 0 | 28 |
| **Total** | 9 | 23 | 18 | 0 | 50 |

## 2. Findings

### Critical

**C01 | Critical | UC01 step 3 (p.18), Fig 3.8 (p.38), UC12 step 10 (p.27), Fig 3.19a (p.51), M_TableSession (p.71-72), C_HistoryController.releaseTable (p.109)**

- Wrong: Release table only clears the lock; it never ends the session. Fig 3.19a calls `releaseLock()`, UC12 says "releasing a table only ends its table session lock", and `endSession()` (p.71) is never called by any control operation or diagram, so `is_active` stays TRUE. The next customer then scans: `findActiveByTable` returns the OLD session, the guard [table free or locked by this device] + [session exists (resume)] holds, and Fig 3.8 answers "session (resumed)". The new customer receives the previous customer's session, hence their cart, orders and payment pages, because every ownership check is made against that session. New contact details would overwrite the old ones. `releaseIdleLocks` has the same problem.
- Rule: NFR Security p.58 ("customers access only their own table session's cart and orders"); business rule: release makes the table ready for the next customer. General best practice (session termination).
- Fix: Make `releaseTable` and `releaseIdleLocks` call `endSession()` (is_active = FALSE and locked_by = NULL). In Fig 3.19a replace `releaseLock()` with `endSession()`. In Fig 3.8 allow resume only when lockedBy = this deviceToken; otherwise create a new session. Align UC01 step 3, the UC12 step 10/postcondition and the p.71-72 and p.109 rows.

**C02 | Critical | Fig 3.19a (p.51) vs UC12 step 10, A5, A6 (p.27)**

- Wrong: The release flow does not implement its own rule. (1) UC12 step 10 says "Check the latest order of the table", but the figure sends no message to :Order, and M_Order has no operation for it. The guard [order of the table is not Paid (A5)] has no data source, and `orderId` in `confirmRelease(orderId)` comes from nowhere. (2) After the `opt`, `releaseLock()` is sent unconditionally, so "if the Cashier cancels, the table stays locked" is not modelled. (3) The page asks for confirmation while the controller call is still running, without a return from :HistoryController. (4) A6 (already released) is missing. (5) The `opt` follows the loop [page open], i.e. release happens only after the page is closed.
- Rule: L06, p.24-25 (messages/returns) and p.36 (alt for if/else); UC flow must match the diagram (L06, p.42).
- Fix: Split into two calls: `releaseTable(tableId)` -> `M_Order.findLatestByTableSession(tableSessionId)`; `alt` [paid] endSession / [not paid] return `confirmationRequired(orderId)`, then nested `alt` [confirmed] `releaseTable(tableId, confirmed=true)` -> endSession / [cancelled] table stays locked / [no active lock, A6] notice. Add the new operation and parameter to p.77, p.109 and Figs 4.2, 4.4b. Put release inside the page loop, or in a `par`.

**C03 | Critical | Fig 3.12a (p.42), Fig 3.18 (p.50), Fig 4.4a (p.67), C_PaymentController.getPaymentInfo (p.103)**

- Wrong: Opening the payment page has no ownership check. Fig 3.12a shows `getPaymentInfo(orderId)` returning `paymentInfo` (total, deadline) with no sessionId and no denial branch. The class table says `getPaymentInfo(orderId, sessionId)` "returns no order data if the order does not belong to the session"; Fig 4.4a shows the one-parameter version. Fig 3.18 A1 also calls `getPaymentInfo(orderId)` for the Cashier, who has no table session, so the documented operation would return nothing to the Cashier.
- Rule: Fixed rule "every customer request (payment page, pay, each refresh) checks that the order belongs to the table session" (also p.98); L06, p.64 (operation parameters must match the message).
- Fix: Fig 3.12a: `getPaymentInfo(orderId, sessionId)` plus `alt` [not this session] accessDenied/denyDisclosure. Fig 4.4a: add sessionId. For the Cashier add a separate operation, e.g. `getCashOrderStatus(orderId)`, and use it in Fig 3.18.

### Major

**M01 | Major | Table table_sessions, row 9 last_activity (p.115)**

- Wrong: "the lock is released after 15 minutes of inactivity". Everywhere else (p.17, 18, 38, 63, 71, 72, 99, 100, 121) it is 2 hours.
- Rule: Fixed business rule: 2 hours; cross-chapter consistency (General best practice).
- Fix: Change to "the lock is released after 2 hours of inactivity (safety net)".

**M02 | Major | Fig 3.12a (p.42), Fig 3.18 (p.50) against Fig 3.12b (p.43)**

- Wrong: Race between payment and expiry. Both payment figures write the payment first (`create(... Success)`, `setStatus(Success)` or `confirm(staffId)`) and only then `Order.setStatus(Paid)`. Neither has a branch for that conditional update failing, and neither states one transaction (Figs 3.11 and 3.17b do). If expiry cancels the order between `recheckPayable()` and `setStatus(Paid)`, the payment is Success (counted as revenue) and the page shows Paid, while the order is Cancelled.
- Rule: Report rule p.37 ("if the status has already changed, the current status is returned"); NFR p.58; L06, p.36 (alt).
- Fix: Send `Order.setStatus(Paid)` first, then `alt` [updated] write the payment / [not updated] return the current status. Add a "one transaction" note to both figures.

**M03 | Major | Fig 3.17b (p.49), C_ServiceController.verifyAssignedWaiter(order, waiterId) (p.107), M_ServiceEvent (p.81)**

- Wrong: The assigned-Waiter check cannot be performed. The controller loads only `Order.findById(orderId)` before `verifyAssignedWaiter()`, but the order has no waiter field: p.81 says service_events.waiter_id "is the only place where the assignment is stored". `M_ServiceEvent.findByOrder(orderId)` exists but is used in no diagram.
- Rule: L06, p.68 (an object can use only what it knows or receives) and p.64; UC10 step 5.
- Fix: Add `findByOrder(orderId)` -> serviceEvent before the check and change the signature to `verifyAssignedWaiter(serviceEvent, waiterId)` (p.107, Fig 4.4b).

**M04 | Major | Fig 3.17a (p.48), C_AssignmentService (p.106), M_ServiceEvent (p.81-82), service_events.order_id UNIQUE (p.119)**

- Wrong: Retry and reassignment are not implementable. `assignWaiter(orderId)` always starts with `createUnassigned(orderId)`, while service_events.order_id is UNIQUE, so a retry or reassignment through assignWaiter would insert a duplicate. M_ServiceEvent also has no operation to return a task to Unassigned (needed by `reassignOpenTasks`, UC10 A4) and none to list all Unassigned tasks (needed by `retryWhenAvailable`). `findOpenTasks(waiterId)` mixes own and Unassigned tasks, so it does not give the set to reassign.
- Rule: L06, p.64 (each message needs an operation on the receiver); L10, p.15 (constraints must be implemented by operations).
- Fix: Guard creation with `opt` [no service event yet]. Add `unassignAll(waiterId)` and `findUnassigned()` to M_ServiceEvent (p.82, Fig 4.2) and name them in the p.106 descriptions.

**M05 | Major | Fig 3.10 (p.40), C_CartController (p.102), M_Cart (p.75)**

- Wrong: `updateCart(cartItemId, qty, notes)` and `removeItem(cartItemId)` carry no sessionId and no check that the cart line belongs to the caller's cart. cart_item_id is an auto-increment integer (p.117), so another table's line could be changed by guessing an id. `addItem` and `getCart` do take sessionId.
- Rule: NFR Security p.58 (own table session's cart only); General best practice (object-level authorisation).
- Fix: Use `updateCart(sessionId, cartItemId, qty, notes)` and `removeItem(sessionId, cartItemId)`; load the cart by session and reject a foreign line. Update Fig 3.10, p.102 and Fig 4.4a.

**M06 | Major | Figs 3.10, 3.11 (p.40-41), M_Cart (p.75), M_CartItem.create (p.76), cart_items (p.117)**

- Wrong: No operation creates a cart or finds the cart of a session: M_Cart has only addItem, getItems, updateItem, recalculateTotal, clear, removeItem. The controllers receive a sessionId but send `getItems()` with no link to it. `M_CartItem.create(itemId, qty, notes)` also omits the NOT NULL unit_price and cart_id, although `checkAvailability` has just returned the price.
- Rule: L06, p.64 and p.68; L10, p.48 (the FK must be filled on the many side).
- Fix: Add `M_Cart.findOrCreateBySession(tableSessionId)` and show it first in Figs 3.10 and 3.11. Change to `create(cartId, itemId, qty, notes, unitPrice)` in Fig 3.10, p.76 and Fig 4.2.

**M07 | Major | Fig 3.13 (p.44), C_TrackingController (p.105), Fig 4.4a (p.67), UC06 step 5 (p.22)**

- Wrong: The refresh loop does not show the repeated ownership check. UC06 says "Each automatic refresh repeats the session check of step 2", but in the loop `getOrderStatus` goes straight to `findById` with no `verifyAccessScope()` and no denied branch. `refreshStatus(orderId, sessionId)`, defined for this purpose, is never used, and Fig 4.4a shows it as `refreshStatus(orderId)`.
- Rule: Fixed rule (each status refresh checks ownership); L06, p.64.
- Fix: In the loop call `refreshStatus(orderId, sessionId)` followed by `verifyAccessScope()` and a denied branch; add sessionId in Fig 4.4a. Prefer sessionId to the vague `accessScope: Object` in getOrderStatus too.

**M08 | Major | Fig 3.14 (p.45), Fig 3.15 (p.46), C_ReviewController (p.103), C_PreparationController (p.105), M_KitchenQueue (p.79)**

- Wrong: The two Kitchen lists have no operations. UC07 step 1 opens an order "from the arrival queue" and the queue polls every 5 s, but C_ReviewController has only getOrder/confirmOrder/rejectOrder/validateReason, and V_OrderReviewPage has no list or poll operation. `M_KitchenQueue.getPendingOrders()` and `remove()` are never called. Likewise no operation loads the Paid/Preparing orders of the preparation board.
- Rule: L06, p.64 (sender and receiver operations) and p.17 (boundary operations = user actions on the screen).
- Fix: Add `C_ReviewController.getPendingOrders()` -> `M_KitchenQueue.getPendingOrders()` and `V_OrderReviewPage.displayQueue(orders)` in a 5 s loop at the top of Fig 3.14. Add `C_PreparationController.getPreparationBoard()` -> `M_Order.findByStatus(...)` in Fig 3.15. Update class tables and Figs 4.1b-4.4.

**M09 | Major | Fig 4.1b (p.62) and text p.61**

- Wrong: The figure claims to be "derived from the Chapter 3 sequence messages" but is stale. It still shows C_PaymentController -> M_TableSession and C_ServiceController -> M_TableSession (left from the old automatic release; Figs 3.12a, 3.17b and 3.18 no longer use TableSession). It misses C_HistoryController -> M_TableSession (Fig 3.19a) and C_StaffController -> C_AssignmentService (Fig 3.21, `reassignOpenTasks`). The text "The only controller-to-controller arrow is C_PreparationController -> C_AssignmentService" is therefore false.
- Rule: L06, p.68 (a message implies a link); L07, p.15 (dependencies reflect message exchange).
- Fix: Remove the two old M_TableSession boxes, add M_TableSession to the C_HistoryController row, add the C_StaffController -> C_AssignmentService arrow and correct the sentence. Logout also returns Waiter tasks (p.99), so state C_AuthController -> C_AssignmentService too.

**M10 | Major | Fig 4.4a (p.67) vs Section 4.2.3.3 (p.101) and Fig 3.20a (p.53)**

- Wrong: Fig 4.4a lists `validateNameAndPrice()`; the class table and Fig 3.20a use `validateItem(data)` and `validateCategory(data)`. The old operation exists nowhere else.
- Rule: L06, p.64 (names and parameters must match).
- Fix: Replace it in Fig 4.4a with `- validateItem(data) : Boolean` and `- validateCategory(data) : Boolean`; fix getPaymentInfo and refreshStatus in the same re-render.

**M11 | Major | UC12 step 8 (p.27), Fig 3.19b (p.52), C_HistoryController.getRecordDetails (p.109)**

- Wrong: The Manager-only contact details are specified but not realised. Fig 3.19b loads only items and payment, never :TableSession, and has no Manager/Cashier branch; `showContactInfo()` (p.97) is in no diagram. M_TableSession has no find-by-id operation, and `getRecordDetails` promises only "order lines and payment details".
- Rule: Fixed rule (contact visible to the Manager only); UC flow must match the diagram (L06, p.42, p.64).
- Fix: Add `opt` [user is Manager] `:HistoryController -> :TableSession : findById(tableSessionId)` and `showContactInfo()`. Add the operation to p.71 and Fig 4.2, and say in p.109 that the controller omits contact data for the Cashier.

**M12 | Major | M_TableSession.last_activity (p.71, 115), releaseIdleLocks (p.72)**

- Wrong: Nothing updates last_activity. It is defined as the "last request of the lock holder", but no operation and no diagram writes it after creation. As designed, the safety net frees the table 2 hours after the first scan even if the customer is still ordering.
- Rule: L10, p.11 and p.19 (specify the methods that update dependent attributes); business rule "2 hours of inactivity".
- Fix: Add `touch()` to M_TableSession (p.71, Fig 4.2) and one sentence in Section 4.2.3: every customer request that passes the session check calls it.

**M13 | Major | Fig 3.8 (p.38), table_sessions constraints (p.115, 121)**

- Wrong: First-scan race. Two phones scanning together can both get "no session yet" and both run `<<create>>`, producing two active sessions with two locks. No UNIQUE constraint prevents it (index 9 is a plain index). The other race result, `acquireLock` returning false (p.72), has no branch: Fig 3.8 shows only "locked".
- Rule: Business rule: one phone holds the table lock; General best practice (check-then-insert race).
- Fix: Lock the tables row (SELECT ... FOR UPDATE) while finding/creating the session and add a "one transaction" note, or add a UNIQUE key that allows one active session per table. Add `alt` [lock not acquired] -> tableInUse.

**M14 | Major | Fig 3.2 (p.32) vs UC01 A3 (p.18)**

- Wrong: The activity diagram claims to cover UC01-UC04 but has no "Table in use" path: after [valid table] it goes straight to "Create or resume table session". The lock is a main business rule and is shown in Figs 3.8 and 4.13.
- Rule: L04, p.13 (activity diagram represents the flow of events) and p.14-15 (decision with guards).
- Fix: After [valid table] add a decision [locked by another phone] -> "Show Table in use" -> final node / [free or same phone] -> "Create or resume table session".

**M15 | Major | UC13 S4, Fig 3.20a/b (p.53-54), M_Category.findAll (p.73), M_MenuItem.findByCategory (p.74), Fig 4.11a (p.128)**

- Wrong: Inactive records cannot be reactivated. The Manager screen loads `Category.findAll()`, defined as "all active menu categories", and `findByCategory`, "active items". Fig 4.11a shows an Inactive "Seasonal" category with an Activate button, and Fig 3.20b has "Deactivate or activate category", so the design cannot return the row the screen displays. A deactivated item likewise disappears for good; M_MenuItem has `deactivate()` but nothing to reactivate.
- Rule: L09, p.6 with L06, p.64 (screens and operations must agree).
- Fix: Add `findAll(includeInactive: Boolean)` to M_Category and M_MenuItem and use it in `getMenuAndCategories()`. Replace item `deactivate()` with `setActive(flag)`, or state that items cannot be reactivated.

**M16 | Major | C_MenuController.menuCache (p.100), C_OrderController.processedRequestIds (p.102), M_KitchenQueue (p.79) vs process view (p.63)**

- Wrong: State is kept in controller attributes although the process view has several "Gunicorn worker processes". Clearing menuCache in the worker that saved the change leaves the copies in the other workers, so sold-out items may show for up to 60 s, against "invalidated immediately". `processedRequestIds : Set` and the "in-memory FIFO view" have the same per-process problem and duplicate orders.request_id and orders.status.
- Rule: L07, p.46 and p.49 (process view); fixed rule on cache invalidation.
- Fix: State that menuCache lives in a cache shared by all workers (e.g. Django database cache). Remove processedRequestIds and `enqueue`/`remove`, or describe them as DB queries.

**M17 | Major | Fig 4.10a, Orders & Transactions (p.126) vs UC12 step 3 and step 9 (p.27)**

- Wrong: The mock-up contradicts the specification. (1) It has no Table filter although UC12 and `enterFilters(dateRange, orderId, table, status, method)` need one; Section 4.4.2.14 and filterForm (p.95) omit it as well. (2) Tables 12, 03 and 07 have Pending orders placed at 10:42-10:45 but show neither "In use" nor Release table, although the first phone holds the lock from the scan onwards.
- Rule: L09, p.6 and p.10 (consistency); fixed rule on the table lock.
- Fix: Add a Table field to the screen, Section 4.4.2.14 and p.95. Show "In use" and Release table on the Pending rows.

**M18 | Major | UC12 step 10 and A5 (p.27), Section 4.4.2.14 (p.135), p.96, p.109**

- Wrong: The release condition tests the wrong thing. "If it is Paid" / "not yet Paid" uses the name of one order status, but at the normal release time the order is Served, and it may be Preparing or Ready. Read literally, every normal release triggers the warning. The outcome for Rejected/Cancelled orders and for a table that never ordered is undefined.
- Rule: Consistency with the state machine, Fig 3.23 (L06.1, p.13-14); business rule: confirm only if not paid.
- Fix: Define it once: "no confirmation when every order of the session is paid (payment Success) or closed (Rejected/Cancelled); otherwise ask", and use that wording on p.27, 96, 109, 135 and in Fig 3.19a.

**M19 | Major | M_Notification (p.82), Fig 3.14 (p.45), notifications table (p.120)**

- Wrong: `notify(total, paymentOptions)` and `notifyRejection(reason)` have no order or recipient, but notifications.order_id is NOT NULL and recipient_type/recipient_id select who sees it. Only `notifyCancellation(orderId)` identifies the order.
- Rule: L06, p.64 (parameters); L10, p.48 (FK).
- Fix: Use `notify(orderId, total, paymentOptions)` and `notifyRejection(orderId, reason)` in Fig 3.14, p.82 and Fig 4.2; state that the recipient is the order's table session.

### Minor

**m01 | Minor | Fig 4.2 (p.64) vs Fig 4.5 (p.112)**

- Wrong: Fig 4.2 has no M_Table-M_Order association although M_Order has table_id and the ERD draws tables-orders; the text (p.63) says multiplicities "follow the foreign keys". M_SalesReport depends only on M_Payment, although order counts and top items come from orders. Order items are 1..* in Fig 4.2 but zero-or-many in the ERD.
- Rule: L05, p.27 (multiplicity); L10, p.48.
- Fix: Add M_Table 1 - 0..* M_Order and «use» M_SalesReport -> M_Order; add an ERD note that at least one item is enforced by the application.

**m02 | Minor | Fig 3.11 (p.41), Fig 3.19a (p.51)**

- Wrong: Two messages have no operation: `showStatus()` / `showStatus(Pending)` on V_CartPage (p.87-88, Fig 4.3a) and `confirm()` on V_HistoryPage (p.95-96, Fig 4.3b).
- Rule: L06, p.64.
- Fix: Drop showStatus, because `showOrderId()` already "Displays the order ID and Pending status", or add it. Make `confirm()` the Boolean return of `confirmRelease`.

**m03 | Minor | Figs 3.9, 3.10, 3.12a, 3.13, 3.14, 3.15, 3.17a, 3.20a, 3.21, 3.22**

- Wrong: View messages differ from their signatures: `displayCart()` vs (cart), `displayItems()` vs (items), `showRejectionReason()` vs (reason), `displayPaymentInfo(total, methods, remaining time)` vs (info), `displayItemsAndTable(tasks)` vs (order). Fig 3.22 `create(revenue, orders, topItems, daily_revenue)` has another order and name than `create(revenue, dailyRevenue, orders, topItems)`. The p.38 convention covers only private self-calls.
- Rule: L06, p.64.
- Fix: Extend the convention on p.38 to display messages, and correct displayItemsAndTable, displayPaymentInfo and SalesReport.create.

**m04 | Minor | Fig 3.12a (p.42)**

- Wrong: The alt guards are not mutually exclusive: an already Paid order satisfies both [repeated request (A4)] and [order not payable (A5)], and [cash selected (A1)] does not say "payable". `recheckPayable()` also runs before the ownership decision, while UC05 step 3 checks ownership first.
- Rule: L06, p.36; UML 2.5.1 (alt operands: at most one is chosen).
- Fix: Use [same method already recorded (A4)], [otherwise not payable (A5)], [payable and Cash], [payable and non-cash]; move the self-call after the ownership branch.

**m05 | Minor | Fig 3.4 (p.34)**

- Wrong: The System records the Cash payment as Pending without first checking that the order is payable; the recheck comes only after the Cashier confirms. UC05 step 3 requires it before any method is recorded.
- Rule: L04, p.13 (flow of events); UC05 step 3.
- Fix: Add "Check order is payable" with [not payable] before the cash/non-cash split.

**m06 | Minor | Fig 3.5 (p.35)**

- Wrong: "Verify assigned waiter and Ready" is followed directly by "Save Served", with no branch for UC10 A2/A3. The conditional "Assign waiter" has no path for a lost race (A5). [paid]/[not paid] also excludes an order already Preparing, which UC08 and Fig 3.15 accept.
- Rule: L04, p.14-15 (decision and guards).
- Fix: Add a decision after each of the two actions; loop the lost race back to the existing merge node.

**m07 | Minor | Fig 3.6 (p.36) vs UC13 S3/S4 (p.29)**

- Wrong: No path for activating/deactivating a category, and the reference check says "referenced by orders" while UC13 and Fig 3.20b check order_items and cart_items.
- Rule: L04, p.13; UC and diagram must match.
- Fix: Add a [toggle category] branch and relabel "Check whether item is referenced by orders or carts".

**m08 | Minor | UC13 S1.2, S4.2, A1, A3 (p.28-29), Fig 3.20a (p.53), p.101**

- Wrong: Image validation is required by the use case but absent from `validateItem` (name, price, category only) and from Fig 3.20a. Category-name uniqueness has no entity query to check it. The duplicate-name branch in Fig 3.20a is labelled A1; the specification calls it A3.
- Rule: L06, p.64; L06, p.42.
- Fix: Add the image to the validateItem description and the figure guard; add `M_Category.isNameUnique(name, excludeId)`; relabel the branch A3.

**m09 | Minor | UC14 A3 (p.30), Fig 3.21 (p.55)**

- Wrong: Changing a Waiter to another role ends the sessions but does not reassign open tasks: the opt guard is only [deactivated staff is a Waiter]. The tasks stay with someone who no longer has a Waiter screen.
- Rule: Consistency with UC10 A4 and the on-duty rule (p.17). General best practice.
- Fix: Use the guard [Waiter deactivated or no longer a Waiter] and extend UC14 A3 and UC10 A4.

**m10 | Minor | Table list, item 10 orders (p.113)**

- Wrong: "Stores submitted orders, ... rejection reason, and assigned waiter." The orders table has no waiter column; p.119 says service_events.waiter_id is "the only place where the assignment is stored".
- Rule: L10, p.46-48; internal consistency.
- Fix: Delete "and assigned waiter".

**m11 | Minor | p.59 (NFR) and p.63 (process view) vs p.17, 71, 115, 121**

- Wrong: Contact data deleted "7 days after the order" in two places, but "7 days after they were saved" (contact_saved_at) elsewhere. The data are saved before any order exists.
- Rule: Cross-chapter consistency (General best practice).
- Fix: Write "7 days after they were saved" on p.59 and p.63 (Chapter 2 also has "7 days after the order").

**m12 | Minor | NFR Query Efficiency (p.58) vs Indexes (p.120-121)**

- Wrong: Section 3.5 says "The indexes are" and lists 8; Section 4.3 has 9. table_sessions(table_id, is_active) is missing and staff_sessions is written "sessions(staff_id)".
- Rule: Cross-chapter consistency (General best practice).
- Fix: Add the ninth index and use the real table name, or refer to Section 4.3.

**m13 | Minor | recheckPayable (p.104)**

- Wrong: "returns true only if the order is Confirmed (Awaiting Payment)". "Confirmed" is not a value of OrderStatus.
- Rule: L05, p.12 (enumeration values); consistency with Fig 3.23.
- Fix: Write "the order is Awaiting Payment".

**m14 | Minor | setAvailability (p.101), saveStatus (p.74), V_ItemAvailabilityPage.selectItem (p.98); selectCreateOrUpdate (p.95) vs saveAccount (p.108)**

- Wrong: The same argument has different types: availability `status` is String in the View, Boolean in the Controller and String in the Model, while the attribute is_available is Boolean. The staff role is `role: String` in the View but `roleId: Integer` in the Controller. validateItem/validateCategory use "Map" while other operations use "Dictionary".
- Rule: L06, p.64 and p.67 (parameter types).
- Fix: Use Boolean `isAvailable`, Integer `roleId` and Dictionary throughout.

**m15 | Minor | M_Order.setStatus(status) (p.77), M_Payment.setStatus(status) (p.80)**

- Wrong: The report promises "UPDATE ... WHERE status = <expected status>" (p.37), but the signature has no expected status and the description says only "Atomically updates".
- Rule: Fixed rule on conditional updates; L05, p.14 (operation syntax).
- Fix: Use `setStatus(expected, new) : Boolean` ("returns false if the status is not expected"), or say so in the two descriptions.

**m16 | Minor | Fig 4.13 (p.136)**

- Wrong: scanQR [valid table] and scanQR [locked by another phone] can both be true. Cart has no way back to the menu although the mock-up has a back arrow and "Add More Items". Order Status (Paid...Served) has no way back to order again, and it lacks the V_OrderStatusPage label the other states have.
- Rule: L06.1, p.14 (guards make the machine deterministic); L09, p.6 (navigation between units).
- Fix: Use [valid and free or same phone]; add Cart -> Digital Menu and Order Status -> Digital Menu; add the class name.

**m17 | Minor | Fig 4.14 (p.137)**

- Wrong: After login the branches are labelled "select Kitchen", "select Cashier"..., but Section 4.4.2.6 says "automatic role-based dashboard redirection". The branches leave the shared line after [valid credentials], not a choice node. The Manager can enter the Cashier screens only from Sales Reports and has no path back; Order Detail has no return.
- Rule: L06.1, p.14 (guards); L09, p.6.
- Fix: Use guards [role = Kitchen] etc. from a choice node; draw the Cashier tab as reachable from any Manager screen, both ways; add Order Detail -> Orders & Transactions.

**m18 | Minor | Fig 4.12 (p.130) vs UC15 (p.30-31), Section 4.4.2.15 (p.135), M_SalesReport (p.83)**

- Wrong: The screen has "Export CSV" and "Avg. order value", which are in no use case, class or interface specification. Conversely, the "order volume by status" required by UC15 step 4 is not displayed (only Orders and Served orders).
- Rule: L09, p.17 (use cases define the interactions).
- Fix: Remove Export CSV; add average order value to the specification or remove it; add a small orders-by-status table.

**m19 | Minor | Fig 4.11b, Staff Accounts (p.129), Section 4.4.2.13 (p.134) vs UC14 step 4 (p.30)**

- Wrong: Existing accounts offer only "Edit Role" and "Deactivate/Activate", but UC14 lets the Manager update username, full name and password, and the login screen (Fig 4.8) tells staff to ask the Manager to reset the password.
- Rule: L09, p.17.
- Fix: Rename the button "Edit" and mention name, role and new password in Section 4.4.2.13.

**m20 | Minor | Fig 4.10b (p.127) vs UC10 A1 (p.25), Section 4.4.2.11 (p.134)**

- Wrong: UC10 shows every logged-in Waiter own tasks plus all Unassigned tasks, but the screen and its specification show only "automatically assigned" tasks and do not distinguish the two. A Waiter pressing Confirm Served on an Unassigned task would get the A2 error.
- Rule: L09, p.10 (informative feedback); fixed rule on Waiter tasks.
- Fix: Add an "Unassigned" section without the Confirm Served button and update Section 4.4.2.11.

**m21 | Minor | Polling statements (p.18, 58, 61, 63) vs Fig 4.9b (p.125), Fig 4.10a (p.126), Fig 3.19a (p.51)**

- Wrong: "All polling (customer status page, Kitchen queue and Waiter task list)" lists three pollers, but the Preparation screen shows "Live - refresh 5s", Cash Verification shows "Live", and UC12/Fig 3.19a refreshes in a loop with no interval.
- Rule: Cross-chapter consistency (General best practice).
- Fix: Extend the list to the preparation board, Cashier list and Orders & Transactions, all 5 s; label the Fig 3.19a loop [every 5 s while page open].

**m22 | Minor | p.36, Section 4.2.2.13 (p.93) vs UC13 S2 (p.28), Section 4.4.2.12 (p.134), Fig 4.11b (p.129)**

- Wrong: Who changes availability is stated two ways: "Switching ... is done by the Kitchen in UC09" and "Item availability is handled by V_ItemAvailabilityPage", but the Manager also edits availability in UC13 S2, in the interface specification and in the item form.
- Rule: Cross-chapter consistency (General best practice).
- Fix: Say on p.36 and p.93: "Daily switching is done by the Kitchen (UC09); the Manager may also set it in the item form (UC13 S2)."

**m23 | Minor | M_Payment.findSuccessfulByPeriod (p.80), Fig 3.22 (p.56) vs Reports rule (p.17)**

- Wrong: Reports group by orders.created_at, but the operation is described as "successful payments within a reporting period", which reads as paid_at. An order created before midnight and paid after it would be counted on different days for orders and revenue.
- Rule: Fixed rule: reports grouped by orders.created_at.
- Fix: Describe it as "Success payments of orders whose created_at is in the period (join on order_id)".

**m24 | Minor | Fig 4.1c (p.63)**

- Wrong: The APScheduler box lists expiry, lock release and purge but not the retry of unassigned Waiter tasks stated in the text below it. The Nginx-Gunicorn link is labelled WSGI; Nginx proxies to Gunicorn over HTTP, and WSGI is the interface between Gunicorn and Django.
- Rule: L07, p.43 (state the protocol of each connection).
- Fix: Add "waiter-task retry" and relabel the link HTTP.

**m25 | Minor | M_Session.role (p.69), M_Role**

- Wrong: role is a plain attribute described as "read from the staff account ... (not stored in staff_sessions)", i.e. it is derived but has no slash.
- Rule: L05, p.13 (derived attributes need "/").
- Fix: Write `/role` on p.69 and in Fig 4.2.

**m26 | Minor | M_Table.status (p.70), tables.status (p.115) - Needs check**

- Wrong: The status "Occupied" exists, but no operation sets it; occupancy is expressed by the table lock. If it were set, `isAvailable()` could block the same phone from resuming.
- Rule: L10, p.11 (dependent data needs an update method); General best practice.
- Fix: Reduce the values to Available/Inactive, or define who sets Occupied.

**m27 | Minor | Fig 4.6 "My Orders" (p.122) - Needs check**

- Wrong: The menu screen offers "My Orders", but no use case, operation or screen-flow arrow lists the orders of a session: UC06 and V_OrderStatusPage handle one orderId, and M_Order has no find-by-session operation (although index 2 is justified by it).
- Rule: L09, p.6; L06, p.64.
- Fix: Add `M_Order.findBySession(tableSessionId)` and a Digital Menu -> Order Status arrow in Fig 4.13, or remove the button.

**m28 | Minor | Section 4.3.2 tables (p.113-120); p.108**

- Wrong: Layout: the Datatype column is too narrow, so types break inside the token: "VARCHAR(20 / )", "VARCHAR(25 / 5)", "DECIMAL(10, / 2)", and "CURRENT_TIMES / TAMP". On p.108 the whole C_HistoryController description is bold, unlike all other classes.
- Rule: General best practice (readability).
- Fix: Widen Datatype (about 1.2 in) by narrowing Nullable/Index; remove the bold on p.108.

## 3. Top 10 fixes

1. C01: end the table session on release (`endSession()`), so the next customer never resumes the previous customer's cart and orders (Figs 3.8, 3.19a; p.18, 27, 71-72, 109).
2. C02 + M18: redraw the Release table part of Fig 3.19a (look up the order, cancel branch, already-released branch) and define the "paid" condition once.
3. C03 + M07: add sessionId and a denied branch to the payment page (Fig 3.12a) and to every status refresh (Fig 3.13); give the Cashier a separate lookup in Fig 3.18.
4. M01: change "15 minutes" to "2 hours" in table_sessions.last_activity (p.115).
5. M02: in Figs 3.12a and 3.18 set the order to Paid first, handle a failed conditional update, and mark one transaction.
6. M03 + M04: load the ServiceEvent before checking the Waiter (Fig 3.17b), and make retry/reassignment possible without a duplicate insert (Fig 3.17a, p.81-82).
7. M09 + M10: re-render Figs 4.1b and 4.4a, which still show old dependencies and operations, and correct the controller-to-controller sentence on p.61.
8. M05 + M06: add sessionId to cart update/remove, and add operations to find/create the cart and to store the unit price (Figs 3.10, 3.11; p.75-76, 102).
9. M12 + M13: define who updates last_activity, and prevent two phones from creating two sessions for one table (Fig 3.8, p.71-72, 115).
10. M08 + M11 + M14: model the missing flows: Kitchen queue and preparation lists (Figs 3.14, 3.15), Manager contact details (Fig 3.19b), "Table in use" (Fig 3.2).

## 4. Checked, no finding raised

- Fig 3.1: actors, Manager -> Cashier generalization and the 15 associations match the actor table.
- Fig 3.23: states, events and guards match UC05, UC07, UC08, UC10, UC11 and Fig 3.12b.
- Fig 4.1a: the Controller -> View arrow is accepted because L07 p.21 says the controller creates/updates View objects.
- Fig 3.3 (flow final nodes) and Fig 3.4 (time event without incoming edge): notation not covered by the lectures, valid in UML 2.5.1.
- 16 Model / 18 View / 14 Controller classes and 14 tables: counts agree in the text, figures, class tables and Chapter 5. ERD columns, types and nullability match the Section 4.3.2 tables; all indexes refer to existing columns.
- Fig 4.12: the top-item revenues equal units x menu price.
- Chapter 5: no contradiction found with Chapters 3-4.
