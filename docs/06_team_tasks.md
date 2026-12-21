# Team tasks: what is left and who builds it

This replaces the task division in `02_mvp_plan_and_tasks.md`. Use case, screen and status names are the ones in our report.

**Where we are:** one full order already works on a real database: scan, menu, cart, submit, confirm, pay, prepare, serve, release the table. Staff login and page protection work too. What is left is listed below.

You can all start at the same time. The sample data has orders in every status, so you never wait for someone else's screen.

## 1. Who does what

| Person | Name | Branch | Use cases | Size |
|---|---|---|---|---|
| **1: Kitchen and Waiter** | | `kitchen-waiter` | UC07 (Reject), UC09, UC10 | Medium |
| **2: Customer and order history** | | `customer-history` | UC01 (name and phone), UC05 (automatic cancel), UC06, UC12 | Medium |
| **3: Manager** | | `manager` | UC13, UC14 | Large |
| **4: Sales report and Word report** | | `reports` | UC15, corrections in the Word report, speed check | Medium |

Person 2 changes the code of the working order flow the most, so it suits whoever wrote that code.

**Only 3 people?** Person 1 also takes UC15. Person 2 also takes the Word report and the speed check.

Already working, so nobody needs to build them: UC02, UC03, UC04, UC08, UC11.

## 2. Your files

Edit only your own files. Then the branches can be merged without problems.

| Person | Code | Pages (in `ui/templates/`) |
|---|---|---|
| **1** | in `ui/staff/views/` and `ui/staff/services/`: `kitchen.py`, `availability.py`, `waiter.py` | `staff/kitchen_*.html`, `staff/availability.html`, `staff/waiter_tasks.html` and their parts |
| **2** | everything in `ui/ordering/`; in `ui/staff/views/` and `ui/staff/services/`: `history.py`, `cashier.py` | `customer/`, `staff/history*.html`, `staff/cashier.html` and their parts |
| **3** | in `ui/management/views/` and `ui/management/services/`: `menu.py`, `accounts.py` | `staff/manage/menu.html`, `staff/manage/accounts.html` and their parts |
| **4** | in `ui/management/views/` and `ui/management/services/`: `reports.py` | `staff/manage/reports.html` and its part |

- `views/` receives a click and shows a page. `services/` holds the rules (the Controller classes in the report). If your file in `services/` does not exist yet, create it.
- **Tests:** create your own file, for example `ui/staff/tests_kitchen.py`. The name must start with `tests`. Don't add to the existing test files, unless a rule you change makes an old test wrong.
- **Shared files:** `models.py`, `migrations/`, `ui/config/`, `ui/staff/auth.py`, `common.py`, `ui/static/` and `urls.py`. In `urls.py` you may add or remove the lines of your own screens. For the others, tell the group first: the change goes to `main` alone, and everyone updates.

## 3. How to start

1. Wait until this version is on `main` (this file exists there).
2. Follow "Running the system" in `README.md`.
3. Create your branch: `git switch main`, `git pull`, `git switch -c <your branch>`.
4. Give your AI the prompt in your section.
5. Save often: commit, then `git push -u origin <your branch>`.

**Rules**
- Push only to your own branch.
- Never run `makemigrations`. Changes to the database tables are a group decision.
- Only one person edits the Word report. Two edited copies can't be merged.
- Read what your AI wrote before you push it. You must be able to explain it.
- Never put a password in the code.
- When your screen uses the database, remove its import of `mock_data` and its `demo` options.

## 4. Decisions already made

Please don't change these alone. If the report, a diagram or an older document says something else, **this list wins**.

- A table can place several orders in one visit. The status page shows them all, newest first.
- The Kitchen confirms first, then the customer pays within 10 minutes. At exactly 10 minutes it is too late.
- A table stays locked until the Cashier presses **Release table**, or after 2 hours without activity. A page that refreshes by itself does not count as activity.
- Revenue and best sellers count only orders with a successful payment.
- Hiding a category hides its items.
- Limits: 20 per cart line, 255 characters for a note or a reject reason, at least 8 characters for a staff password.
- Every status change checks the old status in the same database command, so two people clicking together can't both succeed. Look at `confirm_order` in `ui/staff/services/kitchen.py` for an example.
- For dates, calculate the start and end of the day in Python and compare `created_at` with them. Date functions inside MySQL need extra setup.
- Pages read the menu directly from the database. There is no menu cache.
- The `notifications` table exists but no screen uses it.
- Not included: real payment companies, WebSocket, and exporting reports.

Some functions already exist, are called in the right places, and do nothing yet. **Keep their names.** Their notes say what they must do.

| Function | Who fills it in | Called by |
|---|---|---|
| `reassign_open_tasks`, `retry_waiting_orders` | Person 1 | log out, `end_all_sessions`, `run_jobs` |
| `expire_unpaid_orders`, `release_idle_tables`, `delete_old_contacts` | Person 2 | `run_jobs` |

`end_all_sessions(staff_id)` in `ui/staff/auth.py` is finished. Person 3 uses it.

---

## 5. Person 1: Kitchen and Waiter

**Read first:** report §3.2 UC07, UC09, UC10; `UC07.puml`, `uc09.puml`, `uc10a.puml`, `uc10b.puml` in `report/diagrams/sequence/`.

**Tasks**
- [ ] **UC07 Review Order:** Reject must really change the order to Rejected and save the reason. Today the screen says "rejected", but the order stays Pending.
- [ ] **UC09 Update Item Availability:** list the real items and save Available / Sold Out. Today nothing is saved, so customers can still order the item.
- [ ] **UC10 Serve Order:** fill in `reassign_open_tasks` and `retry_waiting_orders`. Today an order stays stuck if no Waiter was signed in when it became Ready, or if its Waiter leaves.
- [ ] **UC10:** also show Ready orders without a Waiter on the Waiter's screen.

**Finished when**
- [ ] The customer sees the reject reason on the status page.
- [ ] Rejecting without a reason, with more than 255 characters, or after someone else confirmed the order shows a message.
- [ ] A customer can't add an item that the Kitchen just marked Sold Out.
- [ ] An order becomes Ready while no Waiter is signed in. Then Lan signs in, and within 15 seconds they have the task (with `run_jobs` running).
- [ ] When Lan logs out, their open tasks go to Khoa. The same happens when their session ends after 12 hours, or when they become a Cashier.
- [ ] Lan can't mark Khoa's order as Served.

**Prompt for your AI**
> Read `docs/06_team_tasks.md`. I am Person 1 (Kitchen and Waiter), on branch `kitchen-waiter`. Read sections 2 to 5 and the documents section 5 lists, then `ui/ordering/models.py`, `ui/staff/models.py`, `ui/staff/auth.py` and my files. Edit only my files. Work on one task at a time, starting with Reject: explain your plan in simple words, change the code, write tests in `ui/staff/tests_kitchen.py` or `ui/staff/tests_waiter.py`, and run `python manage.py test`. Tell me if the documents disagree with each other instead of guessing.

---

## 6. Person 2: Customer and order history

**Read first:** report §3.2 UC01, UC05, UC06, UC12; `UC01.puml`, `UC05.puml`, `UC05b.puml`, `UC06.puml`, `uc12a.puml`, `uc12b.puml`.

**Tasks**
- [ ] **UC01 Start Ordering Session:** after the scan, show the name and phone page (`contact/`), and save them with the time. Both are optional, and the page can be skipped. Phone A scanning again goes straight to the menu.
- [ ] **UC01 automatic work:** fill in `release_idle_tables` and `delete_old_contacts`.
- [ ] **UC01:** the 5-second refresh of the status page must not count as activity. Today an open phone keeps the table locked forever.
- [ ] **UC05 Make Payment, automatic work:** fill in `expire_unpaid_orders`, including orders waiting for cash. Today an order is cancelled only when someone opens its page.
- [ ] **UC06 Track Order Status:** show all orders of this visit. Today only the newest one is shown.
- [ ] **UC12 Monitor Orders and Transactions:** make the From and To dates work, and add search by table. Today only today's orders are shown, whatever the dates say.
- [ ] **UC12:** refresh the list every 5 seconds and keep the chosen filters. If a refresh fails, keep the last list.
- [ ] **UC12:** show the customer's name and phone in the order details to the Manager only. Release table must ask for confirmation if **any** order of that visit is still Pending or Awaiting Payment.
- [ ] **UC03:** if a price changed after the item was added, show the new price before the order is created. Remove the Undo address `cart/restore/`, which is not in the report.

**Finished when**
- [ ] An order that is never paid becomes Cancelled within 15 seconds after its 10 minutes, without anyone opening a page.
- [ ] With `run_jobs` running, the sample contact "Old Contact" is deleted and "New Contact" stays.
- [ ] A customer can't see or pay an order of another table by typing its number.
- [ ] The Cashier never sees a customer's name or phone.
- [ ] A wrong date in the filter shows a message, not an error page.

**Prompt for your AI**
> Read `docs/06_team_tasks.md`. I am Person 2 (Customer and order history), on branch `customer-history`. Read sections 2 to 4 and 6 and the documents section 6 lists, then `ui/ordering/models.py`, `ui/ordering/services.py`, `ui/ordering/views.py` and my other files. Edit only my files. Work on one task at a time, starting with UC01: explain your plan in simple words, change the code, write tests in `ui/ordering/tests_customer.py` or `ui/staff/tests_history.py`, and run `python manage.py test`. Tell me if the documents disagree with each other instead of guessing.

---

## 7. Person 3: Manager

**Read first:** report §3.2 UC13, UC14; `uc13a.puml`, `uc13b.puml`, `uc14.puml`.

The pages are designed, but they still show and change sample data from memory.

**Tasks**
- [ ] **UC13 Manage Menu and Categories:** list, search, add, edit and hide items and categories in the database. An item that was ever ordered, or is in a cart, can only be hidden, not deleted.
- [ ] **UC13:** upload an item picture. Accept only real JPG, PNG or WebP pictures up to 2 MB, and save them in the `media/` folder (`settings.MEDIA_ROOT`) under a new file name. Put the address in `image_url`; the customer pages already show it.
- [ ] **UC14 Manage Staff Accounts:** list, create and edit accounts, change role, set a new password, deactivate. The Create button does nothing yet, and it needs its own address in `urls.py`. Save usernames in small letters, because login expects that.
- [ ] **UC14:** after a deactivation, a role change or a new password, call `end_all_sessions(staff_id)`. The note inside that function shows how.
- [ ] **UC14:** remove the text "They must change it at next login". The database has no place for that.

**Finished when**
- [ ] A new item appears on the customer's menu, and a hidden one disappears.
- [ ] Price 0, a negative price, an empty name or a duplicate category name shows a message, not an error page.
- [ ] A text file renamed to `.jpg` is refused.
- [ ] A deactivated person is signed out at once and can't log in again.
- [ ] The Manager can't deactivate themselves, and the last active Manager can't be deactivated or given another role.
- [ ] No password is shown after it was saved, and none is stored as plain text.

**Prompt for your AI**
> Read `docs/06_team_tasks.md`. I am Person 3 (Manager), on branch `manager`. Read sections 2 to 4 and 7 and the documents section 7 lists, then `ui/management/models.py`, `ui/staff/models.py`, `ui/staff/auth.py` and my files. Edit only my files. Work on one task at a time, starting with UC13: explain your plan in simple words, change the code, write tests in `ui/management/tests_menu.py` or `ui/management/tests_accounts.py`, and run `python manage.py test`. Tell me if the documents disagree with each other instead of guessing.

---

## 8. Person 4: Sales report and Word report

**Read first:** report §3.2 UC15; `uc15.puml`.

**Tasks: the system**
- [ ] **UC15 Generate Sales Report:** total revenue, revenue per day, number of orders per status, and best sellers, from real orders. The sample data has 30 days of orders. Today the page shows invented numbers.
- [ ] **UC15:** remove the export button and its address.
- [ ] **Speed check:** measure the system with many customers at once, on MySQL. The goals in report §3.5 are 150 customers, 300 requests per minute, and 95% answered within 2 seconds.

**Tasks: the Word report** (edit the Word file only on your branch)
- [ ] Cover page: class code, supervisor, and names, student IDs and emails of all members. Also the `[Name]` places in §2.4.3.
- [ ] The report says 8 members. Ask the group what is correct, then fix §1, §2.3, §2.4 and the cost estimate if needed.
- [ ] §4.3.2, `table_sessions.last_activity`: "15 minutes" → "2 hours".
- [ ] §4.3.1, `orders`: remove "assigned waiter". The Waiter is saved in `service_events`.
- [ ] §3.5: `sessions(staff_id)` → `staff_sessions(staff_id)`.
- [ ] Contact data: write "7 days after they were saved" everywhere (§2.3.4, §3.5, §4.1.1).
- [ ] §4.3.2, `tables`: add the column `table_token`, the random code in the QR link, and update Figure 4.5. Compare the other tables with the three `models.py` files too.
- [ ] Menu cache (`menuCache`) and notifications: say that the first version does not use them, also in the text for UC02, UC09 and UC13.
- [ ] After the final check: update "Limitations" in §5.1, which says the system is not built yet.

**Finished when**
- [ ] The report's revenue equals the sum of successful payments in that period.
- [ ] Rejected, Cancelled and unpaid orders are not in the revenue or the best sellers.
- [ ] A period without orders shows 0, and a wrong date shows a message, not an error page.

**Prompt for your AI**
> Read `docs/06_team_tasks.md`. I am Person 4 (Sales report), on branch `reports`. Read sections 2 to 4 and 8 and the documents section 8 lists, then `ui/ordering/models.py`, `ui/management/views/reports.py` and the reports pages. Edit only my files. Explain your plan for UC15 in simple words, change the code, write tests in `ui/management/tests_reports.py`, and run `python manage.py test`. Tell me if the documents disagree with each other instead of guessing.

---

## 9. Merging

1. Run `git pull --no-rebase origin main` on your branch, then all tests: `python manage.py test`.
2. Open a pull request on GitHub from your branch to `main`. Write which tasks are finished.
3. One other person reads it and tries the screens. Then merge. Any order works.

## 10. Final check, all together

- [ ] Delete `ui/config/mock_data.py`. No screen may need it any more.
- [ ] Run all tests with MySQL 8.
- [ ] Do one full order with two phones: scan, order, confirm, pay, prepare, serve, release the table.
- [ ] Do it again with cash, with a rejected order, and with an order that is never paid.
- [ ] Try to open a Manager page as a Waiter, and another table's order as a customer. Both must be refused.
- [ ] Open the customer pages in Chrome, Safari and Firefox, and the staff pages on a tablet or a small window.
