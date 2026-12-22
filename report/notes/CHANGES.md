- [WP4] M8: mock order 1043 waiter Lan→Khoa (mock_data.py); waiter/cashier shots re-shot
- [WP4] M9: 1051 payment E-wallet→Cash; Cashier "Online Payment Pending" block removed (templates/staff/partials/cashier_body.html); screenshots ca1_cashier, ca2_history, ca3_history_detail
- [WP4] MISSED-4: "Card"→"Bank card" in mock_data.py and staff/views.py (history filter)
- [WP4] m23: removed Reset Password button + Last Login column (accounts_table.html, mock_data.py, login.html wording); shots m2_accounts, m2b_accounts_create_modal
- [WP4] boundary name: availability template comment + Fig 4.14 use V_ItemAvailabilityPage (UC09)
- [WP4] m21: Fig 4.13 redrawn with Contact entry, Invalid QR error, Order Rejected, Awaiting Cash Confirmation; event [guard] labels (image35)
- [WP4] m22: Fig 4.14 login decision [valid]/[invalid credentials], "select <Role>" labels (image36)
- [WP4] M13: UI composites split to 1-screen-per-row: Figs 4.9, 4.10, 4.11 now (a)+(b) (images 31,32,33 + 3 NEW media wp4_fig49b/410b/411b.png, new figure+caption paragraphs "4.9(b)" etc. with " (continued)"). WP2/WP3: renumbering of Ch.4 captions must treat 4.9(a/b),4.10(a/b),4.11(a/b) as pairs; recheck 4.4 text refs to these figures
- [WP2] M10: added boundary class V_ItemAvailabilityPage (new §4.2.2.18); moved availability ops out of V_MenuManagementPage and fixed its description; View count 17→18 in §4.1 text; M_MenuItem.saveStatus / C_MenuController.setAvailability descriptions (Kitchen UC09, Manager UC13) (§4.1, §4.2)
- [WP2] M11: added M_Category.setActive, C_MenuController.toggleCategory, V_MenuManagementPage.requestCategoryToggle (§4.2 tables)
- [WP2] m11/m15: addToCart moved from V_CartPage to V_ItemDetailView; displayItemAndPaymentDetails removed from V_HistoryPage (§4.2.2 tables)
- [WP2] m7: empty () signatures given parameters (showErrorMessage(message), displayItems(items), displayCart(cart)…); M_Cart.clear(): Boolean; types normalised to Integer/String/Boolean/Decimal/Datetime (§4.2 tables)
- [WP2] M9: payment method text → Cash / E-wallet / Bank card (M_Payment.method; payments.method §4.3.2)
- [WP2] m20: §4.1 View bullet reworded "Django templates (server-rendered) + Bootstrap 5 + HTMX"
- [WP2] m6: widened Accessibility column (4.2 method tables) and Nullable column (4.3.2 DB tables)
- [WP2] m24: notifications.recipient_id polymorphic note (§4.3.1 index table, §4.3.2)
- [WP1] M14: Astah style (yellow 255,255,200 fills, Liberation Sans, thin lines, "act"/"sd"/"stm" frame tabs) applied to swimlanes (SW/uml.py), all PlantUML sequences (common_seq.inc), re-rendered (Fig 3.2-3.7 = image3-8; Fig 3.8-3.22 = image10-22,38-41)
- [WP1] M3: Fig 3.2 (AD01) join bar + single activity final, no flow final; Fig 3.5 (AD04) fork removed (image3, image6)
- [WP1] M4: Fig 3.2 actor actions renamed (View order ID..., View new order in queue), System "Show unavailable items / errors" + Customer "Review unavailable items"; Fig 3.3 System "Show updated order state" -> Kitchen "View updated order state" (image3, image4)
- [WP1] M5: Fig 3.5 added System "Set Preparing" and "Set Ready; start waiter assignment" (image6)
- [WP1] M6: Fig 3.14 UC07: Customer lifeline and self-call removed, notify/notifyRejection(reason), note "Kitchen assesses fulfilment" (image14)
- [WP1] M7: «create» at lifeline level for :Order/:OrderItem (UC04, Fig 3.11), :Payment (UC05, Fig 3.12a), :ServiceEvent (UC10a, Fig 3.17) (image13, 15, 18)
- [WP1] M12: new Fig 3.12b UC05 A3 Payment deadline expiry (new media wp1_uc05b.png); UC05 caption now "Figure 3.12a" (no renumbering)
- [WP1] MISSED-1: new Fig 3.23 Order state machine, last figure of 3.4 (new media wp1_stm_order.png); WP3 to add intro sentence
- [WP1] M10 (lifeline): Fig 3.16 UC09 uses :ItemAvailabilityPage (image39); M11: Fig 3.20 UC13 alt branch toggleCategory/setActive (image19); m8: UC04 checkAvailability(itemId) in loop; m9: UC01/02/03 multi-op arrows split; m10: UC01 reordered (contact info before startSession, alt session exists); m11: UC03 addToCart sent to :ItemDetailView; m12: UC08 [order is Preparing] branch; m13: UC09 loop per active category; m14: UC13 loop per category; m15: UC12b uses :HistoryDetailView (image41)
- [WP1] Not done: m19 (INVALID), m2 a/b captions for UC10/UC12 (WP3). Pages after WP1: 119 (Ch.3 = pp.29-53). Backup: docx_work/backup_before_WP1.docx
- [WP2] M1: Fig 4.2 redrawn (media image24) with all associations, multiplicities, composition (Cart◆CartItem, Order◆OrderItem), assignedWaiter/confirmedBy/waiter roles and dashed «use» arrows for M_KitchenQueue/M_SalesReport; intro text updated (§4.1.2.1)
- [WP2] M1/m20: new Figure 4.1(b) Class dependency overview (View→Controller→Model one-way arrows from sequence messages, new media image_wp2_41b.png); Fig 4.1 caption → 4.1(a), added «use» renders/updates arrow and "server-rendered" wording, 18 boundary classes (image23)
- [WP2] M13: Fig 4.3 split into 4.3(a)/(b) and Fig 4.4 into 4.4(a)/(b) at 7 pt (image25/26 + new image_wp2_43b/44b.png); View figure includes V_ItemAvailabilityPage
- [WP2] M2/C2: Fig 4.5 ERD rebuilt in Astah-style crow's-foot (image27), landscape page via new section break, all 17 FKs incl. the 5 missing, paid_at nullable, updated_at columns, legend fixed to UC04 A3 / UC13 A2 / UC14 A3 / UC05 A3
- [WP2] note: figure numbering kept via (a)/(b) suffixes, so Fig 4.6-4.14 numbers are unchanged
- [WP3] C1: removed stray "Vietnam ." / "domain) ;" (§2.3.3); Zezar/sources untouched per user decisions
- [WP3] M9/M10: §2.2.2 payment methods -> Cash / E-wallet (simulated) / Bank card (simulated); §2.2.2 + §2.3.2 menu wording (Manager manages menu UC13, Kitchen toggles availability UC09)
- [WP3] m1/m25: sentence under each of Figs 3.2-3.7; new 3.4 intro (BCE pattern, prefixes omitted, a/b numbering); intro/cross-ref text for Figs 3.12b, 3.14 (UC06 note), 3.23; timing-rule paragraph refs Fig 3.12b
- [WP3] m2: captions Figure 3.17a/b (UC10) and 3.19a/b (UC12), second caption added after first image
- [WP3] m4: "Table 4.1" reference replaced by "Sections 4.4.2.1 to 4.4.2.15"; 4.4.1 intro explains 4.9-4.11 (a)/(b)
- [WP3] m17/m27: implementation terms removed from UC10/UC14/UC15 steps; Astah/PyCharm spelling; m5 UC08-UC15 table column widths aligned to UC01-UC07
- [WP3] Ch.5: 17->18 View classes, blueprint->design, state machine mentioned
- [WP3] Fig 3.23: removed extra Paid->Ready markReady transition (fix_round/WP1/stm_order.py), media wp1_stm_order.png replaced in place
- [WP3] TOC: 26 of 55 cached PAGEREF numbers updated from fresh render; final doc 124 pages, no new headings
- [R2] Fig 3.12b: findExpired()/markCancelled()/notifyCancellation(orderId) added to M_Order/M_Payment/M_Notification tables + Fig 4.2; still-Awaiting-Payment guard (opt); re-rendered, shown at 237 ppi (was 151)
- [R2] Fig 3.8 (UC01): order restored validate -> create session -> opt enterNameAndPhone/saveContactInfo -> displayMenu; showErrorMessage(message) in 3.8/3.15/3.17b
- [R2] Fig 3.16/3.10/3.12a: displayItemList; showRefreshedList added to V_ItemAvailabilityPage; showAddedItem/showUnavailableMessage moved V_CartPage -> V_ItemDetailView; edit ops as alt fragment; showCashInstruction(orderId, amount) on V_PaymentPage; V_HistoryDetailView.openDetail; Fig 4.3(a/b) regenerated
- [R2] Fig 3.23: labels event [guard] / action (pay, confirmCashPayment, expireUnpaidOrders [deadline elapsed] / markCancelled); text: final pseudostates
- [R2] Fig 4.13: duplicate scanQR removed, startSession on [valid table], [deadline expired] Awaiting Cash Confirmation -> Cancelled
- [R2] Fig 4.1(b): C_AssignmentService -> V_ServiceTaskPage arrow added
- [R2] Figure suffix style: 4.1a/4.3a/4.9a... (no parentheses) in captions and text
- [R2] Layout: AD sentences moved before Figs 3.2-3.7 (keepNext), swimlane figs <=7.75in; V_ItemAvailabilityPage table columns widened; 125->123 pages
- [R2] TOC: 27 of 55 cached PAGEREF numbers updated from render (final 123 pages, verify/final2/r.pdf)
- [SR] Sequence diagrams reverted to the OLD shared style (white participants, Inter font 13, old spacing): common_seq.inc.astah = backup of Astah version, common_seq.inc restored from .bak; no per-diagram overrides found in SQ1/SQ2 .puml (content unchanged); all 18 re-rendered via plantuml.jar into docx media image10-22,38-41 (UC05b = wp1_uc05b.png, UC10b=image40, UC12b=image41), sizes <=6.5x8.6in, aspect kept. Swimlane/state-machine/Ch.4 figures untouched. Residual: lifelines pass behind some fragment guard text and the «create» arrowhead touches the new object's colon (inherent to old style).
- [SR] Fig 4.1b redrawn (sr/fig41b_v2.py -> image_wp2_41b.png, 6.50x8.57in, 8.2pt text): three package columns View/Controller/Model, one row per controller, view-bus -> controller -> model group with straight orthogonal arrows; AssignmentService->ServiceTaskPage and V_Dashboard kept. Fig sits on a portrait page; page 57 now partly blank (figure moved whole to p.58).
- [SR] TOC cached PAGEREF refreshed (16 of 55); final 124 pages (verify/final3/Group8_Final_Report_revised.pdf). Backup: docx_work/backup_before_seqrevert.docx

## [R3-SA] Sequence diagrams UC01–UC07 (sources/PNGs in r3/SA/*.puml)
- A1 Fig 3.14: Reject branch now findById → alt [status is Pending] setStatus(Rejected)+saveReason+notify / else staleOperation.
- A2 Fig 3.11 (+B19): findByRequestId(requestId) returns existing order/current status; create(tableSessionId, requestId, total, timestamp, Pending); note one transaction (order, items, cart.clear()); checkAvailability returns {available, price}.
- A3/A4 Fig 3.12a: findById → status, deadline, tableSessionId; first guard [order does not belong to session]; payable while now < deadline (T = 10 min note); cash→card uses Payment.updateMethod(method) in opt (else create). Fig 3.12b unchanged (already consistent).
- A5 Fig 3.10: opt [customer adds an item]; separate removeItem(cartItemId) branch → Cart.removeItem → opt [cart is empty]; edits keyed by cartItemId.
- A6 Fig 3.13: getOrderStatus(orderId, accessScope) inside loop [while status not Served, Rejected or Cancelled]; rejection reason shown on refresh.
- B18 Fig 3.9: default getMenuItems() (all active, grouped by category); chooseCategory is opt.
- B14 Figs 3.8–3.14: display ops to actors are solid arrows; dashed only for returned data.
- R2-28 Fig 3.8: findActiveByTable → alt [table locked by another device] tableInUse/showTableInUse else TableSession.acquireLock(deviceToken) then resume/create; startSession(tableId, deviceToken); note on release (Paid+Served or 15 min).
- Media replaced: image10,11,12,13,15,16,14.png. Backup docx_work/backup_before_R3_SA.docx.

## [R3-UI]
- R2-41: Cashier Cash Verification has a search box (table number / order ID; GET ?q= + HTMX live filter, polling keeps the filter). Fig 4.10(a) image32 replaced (p.113).
- R2-42: Fig 4.12 donut legend "Card" -> "Bank card" (mock data/chart already said "Bank card"; old screenshot was stale). image34 re-shot/replaced (p.117). No other "Card" labels found.
- R1-6.4: new screen `/contact/` (V_ContactInfoView, UC01): name + phone optional, "Kept 7 days only to contact you about this order.", Skip / Continue. QR scan now redirects here before the menu. Added to Fig 4.6.
- R2-28: new screen `/table-in-use/` ("Table 07 Is In Use" + Ask Staff for Help; `/t/<token>/?demo=locked`). Added to Fig 4.6 (legible, 2 rows x same scale).
- Fig 4.6 (image28, p.109) rebuilt as 5 phones; caption now "Customer mobile start-of-session screens (optional contact info, table in use), digital menu, category filter and item detail prototype". rId/media names kept, extents updated.
- Deadline: payment page now says "Pay within 10 minutes" (from PAYMENT_WINDOW_MINUTES); tracker hint reads from the same constant; Fig 4.7 payment tile not rebuilt (Fig 4.7 image NOT replaced – still shows "Please pay within" + countdown; TODO if lead wants it refreshed).
- Preview /home/user/qr_cafe_ui/preview/1_khach_hang_dien_thoai.png regenerated (10 tiles; no old build script existed, script at r3/UI/preview.py).
- Scripts: /home/user/report_extract/r3/UI/{build_figs.py,apply.py}. Backup: docx_work/backup_before_R3_UI.docx.

## [R3-SB] Sequence Figs 3.15-3.22 + activity Fig 3.5 (media replaced in place; sources in r3/SB/src, r3/SB/sw35.py)
- A6 Fig 3.19a: loop with alt [refresh ok] updateStatusDisplay / [refresh fails] keepLastKnownList+allowRetry; note that final-state orders (Served/Rejected/Cancelled) are no longer re-checked.
- A7 Fig 3.21: isUsernameUnique(username, excludeStaffId); opt [new password entered] hashPassword; opt [account deactivated or role changed] Session.invalidateAll(staffId) (new :Session lifeline).
- A8 Fig 3.22: group loop(1,*) [another period requested]; findByPeriod by created_at; computeRevenue / countOrdersByStatus / sumItemQuantities separate, note revenue = 0 without Success payments; create(..., daily_revenue).
- A9 Fig 3.20: Category.findAll() before loop; exists(categoryId) only in [menu item] branch; isReferenced(itemId) (order_items + cart_items); invalidateMenuCache() after every save/deactivate/delete/toggle.
- B16 Fig 3.15: markReady -> findById -> alt [status is Preparing] setStatus(Ready)+assignWaiter / else ignoreUpdate.
- B17 Fig 3.18: confirmCashReceived inside alt [found and payable]; guards disjoint, [else] branches.
- B20 Fig 3.5: added "Verify assigned waiter and Ready" before "Save Served"; also relabelled find/assign/poll actions (on-duty, fewest open tasks, conditional update, poll every 5 s).
- R2-37/R2-31/R2-11/R2-10 Figs 3.17a/b: assignment loop over on-duty waiters (fewest tasks first) with assignIfUnassigned (one transaction, loser retries), no on-duty waiter -> stays Unassigned; AssignmentService no longer messages the view; V_ServiceTaskPage loop every 5 s -> C_ServiceController.getAssignedTasks(waiterId); 3.17b: markServed + setStatus(Served) + setAvailable(true) under one-transaction note.
- B14 Figs 3.15-3.22 (incl. 3.16, 3.19b): all view->actor display messages now solid arrows, no operation names on dashed returns to actors.
- Deviations: new ops introduced: ServiceEvent.createUnassigned(orderId), ServiceEvent.assignIfUnassigned(orderId, waiterId), StaffAccount.findOnDutyWaiters(), ServiceEvent.findOpenTasks(waiterId), MenuController.invalidateMenuCache(); setAvailable(false) at assignment removed (waiters may hold several tasks).
- UPDATE R3-UI: Fig 4.7 (rId36) WAS then rebuilt/replaced with the new payment shot ("Pay within 10 minutes"); the TODO line above is obsolete.
- [R3-SB follow-up] Fig 3.19b: removed actorScope/scope (Cashier sees full history); A3 branch narrowed to [user is not Cashier or Manager] -> accessDenied (UC12 actors: Cashier, Manager inherits).

## [R3-TXT]
- B12: cost table total -> ~26,500,000 VND/year (209,000x12 + 2,000,000x12 = 26,508,000); payback remark (B31) added to 2.3.3 conclusion; limitations sentence in 5.1.
- B13: UC13 split into S1-S4 sub-flow tables; item/category validation separated; A2 checks order_items and cart_items.
- B15/R2-31/R2-11/R2-37: UC10 rewritten (on-duty assignment, assignIfUnassigned, reassignment, polling 5 s, served_at step 6).
- A8: UC15 A2, created_at basis. UC01 (startSession/acquireLock, A3 Table in use), UC03, UC04, UC05, UC06, UC07, UC09, UC12 (A3 now role check only), UC14 updated.
- Business rules list added after actor table in 3.1; 3.1 sentence rewritten (m27); T=10 min; MoSCoW (R2-34); NFR numbers + indexes (R2-35, in 3.5).
- B29: [1]-[11] cited ([10] only in 3.5 usability bullet). B30: purpose/scope, AS-IS, structure paragraphs; redundant tail of 1.2 last sentence removed.
- Names used: assignIfUnassigned, startSession/acquireLock as given by lead. TOC refreshed.

## [R3-CH4]
- A10 (Fig 4.2 + §4.2 tables): derived attrs /total_amount (M_Cart), /subtotal (M_OrderItem), /priority_order (M_KitchenQueue); «enumeration» OrderStatus and PaymentStatus drawn in Fig 4.2 and used as types of M_Order.status/M_Payment.status (+ setStatus/create params); new paragraph under §4.2.1. Ops: M_Order.create(tableSessionId, requestId, total, timestamp, status), findByRequestId, findById (status, deadline, tableSessionId), M_Payment.updateMethod, M_Cart.updateItem/removeItem(cartItemId), M_MenuItem.checkAvailability -> {available, price}, isReferenced(itemId) (replaces isReferencedByOrders), findAllActive, M_StaffAccount.isUsernameUnique(username, excludeStaffId), findOnDutyWaiters (renamed from findEligibleWaiters), M_Session.invalidateAll, M_TableSession.findActiveByTable/acquireLock/releaseLock/releaseIdleLocks/purgeContactInfo + attrs locked_by,last_activity, M_ServiceEvent.createUnassigned/assignIfUnassigned/findOpenTasks, C_ServiceController.getAssignedTasks(waiterId), C_SessionController.startSession(tableId, deviceToken), C_CartController.removeItem/updateCart(cartItemId..), C_PaymentController.pay(orderId, sessionId, method)/recheckPayable(orderId, sessionId), C_AssignmentService.reassignOpenTasks, C_MenuController.invalidateMenuCache + menuCache rule (invalidate on save/availability change, 60 s expiry), V_CartPage.editItem/removeItem(cartItemId), V_OrderingWebsite.showTableInUse, V_ServiceTaskPage.pollAssignedTasks + showErrorMessage(message), M_SalesReport.daily_revenue + create(revenue, dailyRevenue, ...).
- Fig 4.3a/b, 4.4a/b regenerated with plain frame labels ("View – staff classes" etc.); Fig 4.1b: C_AssignmentService->V_ServiceTaskPage push removed, V_ServiceTaskPage->C_ServiceController polling kept with "polls getAssignedTasks() every 5 s" label; duplicate view chips kept (explained in text); Fig 4.1a text 14 «entity» + 2 «service».
- A11: new Figure 4.1c deployment diagram (dd frame, Astah style) + process-view paragraph (4+1) after Fig 4.1b; §4.1.1 heading renamed "Package and Deployment Diagrams" (TOC entry + cached PAGEREFs refreshed).
- B21 daily_revenue; B27 orders.table_id denormalised read shortcut (DB table + paragraph); B28 M_KitchenQueue/M_SalesReport restereotyped «service» (non-persistent), enqueue/remove kept as in-memory view ops; DB: Indexes table (8 indexes, R2-35 targets), UNIQUE request_id listed, table_sessions locked_by/last_activity, service_events.waiter_id/assigned_at nullable (unassigned task), 7-day contact purge note; ERD regenerated.
- B26 15-interface to 18-View-class mapping table in §4.4.2 (UC01 contact entry and "Table in use" folded into V_OrderingWebsite; V_Dashboard = staff shell). B24 keepNext + cantSplit on the 15 interface tables. R1-4.6 SRP sentence in §4.2 intro. Class-table Method/Output columns widened to avoid mid-word wraps (incl. notifyCancellation).

## [R4-P2] Ch3 UC08-UC15 diagrams + Fig 3.5
- F1: Fig 3.20 split into 3.20a (add/edit, image19.png) and new 3.20b (delete/deactivate, toggle category, Cancel A4; media image_r4_20b.png, rIdR4P2b). Captions with (1/2),(2/2). Sources r4/P2/src/uc13a.puml, uc13b.puml.
- F3/F20: Fig 3.17b setAvailable removed; Fig 3.5 "Wait for an on-duty waiter", "Set waiter available again" removed; 3.17a guard "on-duty Waiter found".
- F9: Fig 3.16 invalidateMenuCache. F11: Fig 3.18 recheckPayable(order) + opt [order already Served] releaseLock. F13: Fig 3.17b opt [payment Success] releaseLock (:TableSession).
- F14/F18: Fig 3.22 names verified (computeRevenue/countOrdersByStatus/sumItemQuantities); :SalesReport participant with «create». F15: Fig 3.17a note/return text (own + Unassigned tasks). F21: Fig 3.21 opt [deactivated staff is a Waiter] reassignOpenTasks(staffId) + note.
- B14 leftovers: Fig 3.15 ignoreUpdate(currentStatus) -> return "currentStatus"; Fig 3.19a split two-op arrow.

## [R4-P1] Ch3 sequence UC01/03/04/05/07 + Fig 3.23
- F7: Fig 3.8 finder on :TableSession, resume -> acquireLock; no session -> newSession «create» (takes lock); Fig 3.11 finder on :Order, new object newOrder:Order; Fig 3.12a existing :Payment vs cashPayment/newPayment «create».
- F8: Fig 3.12a inner fragment opt->alt; setStatus(Success) only on the updateMethod branch (needs M_Payment.setStatus).
- F11: Fig 3.12a calls PC.recheckPayable(order) before the alt. F12: guards A2 ownership / A5 not payable. F13: opt [order already Served] -> TableSession.releaseLock() after setStatus(Paid).
- F16: Fig 3.8 saveContactInfo(name, phone) sent to TableSession. F18: :KitchenQueue control icon (Fig 3.11).
- B14 leftovers: staleOperation(status)->"current status (changed)" (3.14), cashPending->"cash payment pending (orderId, amount)", double-operation arrows split (3.10, 3.11).
- F24: Fig 3.23 initial transition has no trigger/guard; paragraph already read "final state" (done by another package).

## [R4-P4]
F2 empty paragraph before References removed (no blank page); F3/F20 availability wording removed (UC10 step 6/A1/postcondition, §3.3, 4.1.1 text); F12 UC05 A2 split + new A5; F13 releaseLock/scheduled jobs text (UC01 A3, lock rule); F15 findOpenTasks = own + unassigned; F16 contact on table session, Manager-only in history detail (UC12 step 8), 7-day purge; F21 UC14 A3 reassignment; F22 polling 5 s (NFR, 3.3, process view); F23 CASE tools; F24 "final state"; F26 Fig 3.1 caption own paragraph; §3.4 intro lists Figure 3.20a/b. TOC page numbers refreshed (19 changed).

## [R4-P3] Chapter 4 (scripts/PNGs: r4/P3; edit script r4/P3/edit4.py; backup docx_work/backup_before_R4_P3.docx)
- F3: removed M_StaffAccount.is_available/setAvailable, staff_accounts.is_available, "waiter availability" in class/table descriptions; assignmentPolicy/retryWhenAvailable wording (name kept).
- F4: removed orders.assigned_waiter_id, M_Order.assigned_waiter_id/assignWaiter, assignedWaiter association; Fig 4.2 ServiceEvent-StaffAccount "waiter" end 0..1; ERD regenerated (16 FKs).
- F5: index service_events(waiter_id, served_at) (+ table_sessions(table_id, is_active) = index 9). §3.5 NFR bullet is Ch3 – not touched.
- F6: searchHistory(filters), findByFilters(filters), noDisclosure/descriptions reworded.
- F8: M_Payment.setStatus(status : PaymentStatus), V_PaymentPage.denyDisclosure().
- F10: Fig 4.1b redrawn: C_StaffController->M_Session, C_PreparationController->C_AssignmentService, C_ServiceController/C_PaymentController->M_TableSession (releaseLock); removed C_AssignmentService->M_Order and C_ServiceController->M_StaffAccount; Model column header "Model («entity» / «service»)"; text added.
- F11: C_PaymentController.recheckPayable(order): Boolean (private). F13: releaseLock/releaseIdleLocks/purgeContactInfo + controller descriptions say who calls what. F14: computeRevenue(payments), countOrdersByStatus(orders), sumItemQuantities(orders). F15: findOpenTasks/getAssignedTasks descriptions.
- F16: M_TableSession.contact_name/contact_phone/contact_saved_at + saveContactInfo(name, phone); table_sessions columns; V_HistoryDetailView.showContactInfo() + contactInfo (Manager only).
- F17: Cart ◆ CartItem 0..*. F18: Ch4 already consistent («service» on both). F19: order_items.subtotal stated as cached copy of /subtotal.
- F22: Fig 4.1b "polls every 5 s" labels (status page, Kitchen queue, task list), Fig 4.1c label, process-view text (another agent had already changed that sentence).
- F25: "Table 4.1" caption on the 15->18 mapping table; Fig 4.13 has new "Table in use" state ([locked by another phone]) + return arrow; text in 4.4.3.
- F27: Fig 4.6 reduced to 4.66x6.85 in; §4.4 intro and Fig 4.6 now share p.121. TOC cached numbers refreshed (12 changed). Total 139 pages (LibreOffice).

## [R5-fix39]
- M28/M29: /home/user/qr_cafe_ui mock_data.py (TOP_ITEMS: top-5 = 14.48M < 27.75M, units x price = revenue; duplicate TOP_ITEMS removed), views.py/report_body.html/kpi.html (donut + "vs prev." removed); Fig 4.12 re-shot (image34.png); §4.4.2.15 Content cell + 1 sentence (UC12 filter / run report per period).
- M10+M23: §3.4 intro: conditional-update sentence + private-self-call convention sentence.
- M12: Fig 3.23 labels (wp1_stm_order.png, source r5/stm_order.py). M15: Fig 3.20a (image19.png, r5/uc13a.puml); C_MenuController table: validateItem(data)/validateCategory(data) replace validateNameAndPrice.
- M19 UC10 precondition; m38 sentence in §4.3.1; m39 §5.1; M24 sentence after Fig 4.1b text.
- Not touched: C01, C02, table-lock text.

## [R5-C02]
- C02: getPaymentInfo(orderId, sessionId) and refreshStatus(orderId, sessionId) (§4.2.3.7, §4.2.3.8; Input cells + description "returns no order data if the order does not belong to the session"); intro sentence under §4.2.3 heading on server-side sessionId from cookie; UC06 step 5 note "Each automatic refresh repeats the session check of step 2." No figures redrawn. Backup: docx_work/backup_before_R5_C02.docx

## [R5-C01] Table lock: 2 h idle timeout, manual "Release table" (UC12), no auto-release on Paid+Served
- Text: §3.2 table-lock paragraph, UC01 A3, UC10 step/postcondition, process view, M_TableSession (last_activity, endSession, releaseLock, releaseIdleLocks), C_SessionController (lockTimeoutMinutes=120, releaseExpiredLocks→releaseIdleLocks(120)), C_PaymentController pay/confirmCashPayment and C_ServiceController confirmServed (no releaseLock), table_sessions data note, §4.4.2.14.
- UC12 spec: Usage, steps 9-10 (Release table), A5 (order not Paid → confirm), A6 (already released), postcondition. New: V_HistoryPage.releaseTable/confirmRelease/showTableReleased, C_HistoryController.releaseTable(tableId).
- Figures redrawn: 3.8 (note), 3.12a, 3.17b, 3.18 (releaseLock opt removed), 3.19a (opt Release table), 4.3b, 4.4b (new methods; C_MenuController box synced to validateItem/validateCategory), 4.10a (UI re-shot). Sources r5/C01/src.
- UI /home/user/qr_cafe_ui: TABLE_LOCK_TIMEOUT_MINUTES=120; history screen "In use" badge + "Release table" button (confirm modal when unpaid), route staff:release_table.

## [R6-P4] UI prototype, Figs 4.6/4.10a/4.11b/4.12/4.13, section 4.4 text (sources r6/P4; backup docx_work/backup_before_R6_P4.docx)
- m27: "My Orders" button removed (Fig 4.6 re-shot).
- M17/M18: Orders & Transactions has a Table filter; In use + Release table also on Pending rows; confirmation when the table has an unpaid open order; 4.4.2.14 wording canonical; Fig 4.10a re-composed.
- m19: "Edit Role" -> "Edit" (form: full name, username, role, new password); Fig 4.11b re-composed; 4.4.2.13.
- m18: Export CSV and Avg. order value removed; "Orders by Status" table added (sums to 412); Fig 4.12; 4.4.2.15.
- m16: Fig 4.13 guard [valid and free or same phone], Cart -> Digital Menu, Order Status -> Digital Menu ("order again"), V_OrderStatusPage label (r6/P4/flows.py); 4.4.3 sentence.
- m20 (4.4.2.11), m21 (every 5 s in 4.4 text), m11 ("deleted 7 days after it was saved", 4.4.2.1).

## [R6-P2]
- Specs: UC07/UC08/UC11/UC12 5 s refresh; UC10 A1 (m20); UC11 step 6 Paid-first in one transaction (M02); UC12 steps 8, 10, A5, A6, postcondition (C01, C02, M18, m11); UC13 inactive records (M15); UC14 A3 open-task procedure (m09).
- Figures (sources r6/P2/src): 3.14 (M08, M19), 3.15 (M08), 3.16 and 3.21 (m14 isAvailable/roleId), 3.17a (M04), 3.17b (M03), 3.18 (C03, M02), 3.19a (C01, C02, m02, m21), 3.19b (M11), 3.20a (M15, m08), 3.20b (setActive).
- 3.5 NFR: polling list (m21), indexes -> Section 4.3 (m12), "after they were saved" (m11).

## [R6-P1] Chapter 3 customer side (sources and apply.py in r6/P1; backup docx_work/backup_before_R6_P1.docx)
- C01/M13: Fig 3.8 (guards, resume only on locked_by = deviceToken, release ends the session, one-transaction row-lock note); UC01 step 3, A3; Table lock rule.
- C03/M02/m04: Fig 3.12a getPaymentInfo(orderId, sessionId) + denied branch, ownership before recheckPayable, exclusive guards, getPayment(orderId) lookup, setStatus(Paid) first with [updated]/[not updated], one-transaction note; UC05 steps 1, 4, A2, A4, A5.
- M05/M06: Fig 3.10 sessionId on update/remove, foreign line rejected, findOrCreateBySession(tableSessionId), create(cartId, ..., unitPrice); UC03 steps 2, 5, new A4.
- M06/M08/m02/M16: Fig 3.11 findOrCreateBySession, KitchenQueue lifeline and enqueue removed, showStatus removed; UC04 step 5, A3.
- M07/m21: Fig 3.13 loop every 5 s with refreshStatus(orderId, sessionId), verifyAccessScope(orderId, sessionId), denied branch.
- M14: Fig 3.2 "locked by another phone" decision; intro sentence.
- m03/m05-m07/m22: 3.3 and 3.4 intro sentences, Fig 3.6 intro. m11: UC01 step 4. m21/M16: polling and shared-cache rule in 3.1.
- Figs 3.10 and 3.12a use font size 18 and wider message wrap (6.4 / 6.2 pt effective).
- M15: item form has an Active switch (reactivation); Fig 4.11b re-composed; 4.4.2.12.

## [R6-P3] Chapter 4 sections 4.1-4.3 + m11 in Chapter 2 (scripts/PNGs r6/P3: edit.py, *_r6.py, figsplit6.py; backup docx_work/backup_before_R6_P3.docx)
- Class tables: C01 (releaseLock removed, endSession/releaseIdleLocks end the session), C02/M18 releaseTable(tableId, confirmed) + M_Order.findOpenByTableSession, C03 getCashOrderStatus, M02, M03, M04, M05, M06, M07, M08, M11 findById, M12 touch(), M15 (includeInactive = False optional, setActive), M16 (shared cache, processedRequestIds removed), M19, m03, m08, m13, m14, m15, m22, m23, m25, m28 (bold descriptions unbolded).
- DB/4.3: M01, M13 sentence, m10, m26, m28 column widths. 4.1 text: M09, m01, m21, M16. Ch2 m11.
- Figures 4.1b, 4.1c (M09, m24), 4.2 (m01, m25), 4.3a/b, 4.4a/b (M10), 4.5 (ERD legend note, m01).
