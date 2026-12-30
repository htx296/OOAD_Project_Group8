# QR Cafe: English presentation script and Q&A

About 12 minutes, following `Group8_QR_Cafe_Slides.pptx` slide by slide. Bold phrases are the ones to stress.

## Outline

| Part | Slides | Time | Message |
|---|---|---|---|
| 1. Problem and solution | 1–4 | 2:15 | Orders get lost in hand-overs; one scan connects five roles |
| 2. Workflow and rules | 5–8 | 3:15 | Who does what, and what keeps orders in order |
| 3. Design | 9–13 | 3:30 | Payment, architecture, traceability, data |
| 4. Demo | 14 | 1:35 | Order #1052 from scan to served |
| 5. Testing, limits, close | 15–17 | 1:25 | What we checked and what is left |

## The workflow in one minute

Learn this part by heart. It also answers "Can you summarise your system?"

> The customer scans the QR code on the table, picks drinks and submits the order. The order is **Pending**.
> The Kitchen reviews it. If they confirm, it becomes **Awaiting Payment** and a ten-minute timer starts.
> The customer pays by cash, e-wallet or card. For cash, the Cashier confirms the money. The order is now **Paid**.
> The Kitchen starts making it: **Preparing**. When it is finished, it is **Ready**, and the system assigns a Waiter.
> The Waiter brings it to the table and marks it **Served**.
> There are two early exits: the Kitchen **rejects** the order with a reason, or nobody pays in time and it is **cancelled**.

## Script

### Slide 1. Title (0:15)
Good morning, teachers and classmates. We are Group 8, and this is our QR code ordering system for small cafes. For the next twelve minutes we will follow one order, from the scan at Table 7 to the cup on the table.

### Slide 2. Problem (0:45)
In a small cafe, a customer waits until a waiter notices them. The waiter writes the order by hand and passes it to the kitchen on paper, or just by voice. To know where the order is, the customer has to ask. At the end of the day, the manager adds up paper slips.

**Every hand-over is a chance to lose, misread or delay an order.** Small cafes also have few staff and a small budget, so the tool has to be cheap and easy to use.

### Slide 3. Solution (0:45)
Our answer starts with one scan, and it connects five roles. The customer orders, pays and tracks the order on their own phone. The Kitchen confirms and prepares. The Cashier confirms cash. The Waiter serves. The Manager runs the menu, the staff accounts and the reports.

**There is no app to install and no customer account.**

### Slide 4. Scope (0:30)
We chose to finish one workflow completely: ordering at the table. E-wallet and card payments are simulated. A real payment gateway, delivery, stock tracking and a native app were left out on purpose, to fit eight people and fourteen weeks.

### Slide 5. Use cases (0:50)
We have five actors and fifteen use cases. The customer needs no login. The other four are staff and must sign in.

The Manager is a specialised Cashier: the Manager can do everything a Cashier does, plus menu, accounts and reports. The amber use cases are the path of our order, number 1052.

### Slide 6. Business rules (0:50)
Four rules keep a busy cafe in order.

- One: the first phone to scan holds the table. A second phone sees "Table in use".
- Two: after the Kitchen confirms, the customer has ten minutes to pay.
- Three: a ready order goes to the on-duty Waiter with the fewest open tasks.
- Four: the Cashier or the Manager releases the table when the customer leaves. If they forget, an idle visit ends after two hours.

### Slide 7. Ordering activity (0:45)
Before the Kitchen sees an order, the system checks three things. Is the QR link valid? Is the table free, or held by this same phone? And is the cart still correct: are the items available, are the prices unchanged, is it within the size limits?

If something is wrong, the customer goes back and fixes the cart. If everything is right, a Pending order enters the Kitchen queue.

### Slide 8. Order states (0:50)
This is the life of an order. It moves through six states: Pending, Awaiting Payment, Paid, Preparing, Ready and Served. Only two exits stop it: Rejected and Cancelled.

The important point is this: **each change is written only if the order is still in the expected state.** So if two people press a button at the same moment, the order moves once, not twice.

### Slide 9. Payment sequence (1:00)
Now the payment. The customer chooses a method, and the page calls `pay`. The controller reads the order again, checks that it belongs to this table session, and calls `recheckPayable`: is the order still waiting for payment, and is it still inside the ten minutes?

**The server decides, never the clock on the phone.**

For e-wallet or card, the order becomes Paid and the payment is recorded in the same transaction: both, or neither. For cash, we only record a pending payment and send the customer to the counter. The order becomes Paid when the Cashier confirms.

### Slide 10. Architecture (0:45)
The system follows MVC and runs on one server. Phones and staff devices need only a browser. Nginx receives the request and passes it to Django. Inside we have eighteen View classes, fourteen Controller classes and sixteen Model classes.

Next to it, a separate scheduler does the work nobody clicks for, such as cancelling unpaid orders. Status and list pages refresh every five seconds.

### Slide 11. Traceability (0:30)
Does the code do what we analysed? Take one rule: cash is accepted only before the deadline. It is step 5 of use case 11. In the design it is the operation `recheckPayable`. In the code it is one `if` in `cashier.py`. And one test confirms the cash ten seconds too late and expects the order to be cancelled.

### Slide 12. Data model (0:45)
The database has fifteen tables. These seven carry an order. A table has many visits, and each order belongs to one table and one visit. An order has several lines and at most one payment.

Note that `order_items` **keeps the name and price at the time of ordering**. If the cafe changes a price tomorrow, yesterday's bill stays the same.

### Slide 13. Screens by role (0:30)
Each role opens only its own screens. Customers use their phones without a login. Staff sign in, and the server checks the role on every request, not only in the menu.

### Slide 14. Demo video (1:35)
Press Next once to play the video (1:26). Speak at these times:

| Time | Say |
|---|---|
| 0:00 | This is order 1052 at Table 7, recorded on our real system. The customer scans the code. |
| 0:09 | They choose two salted cream coffees with less sugar, one mango passion fruit smoothie and one croissant, 174,000 dong in total, and submit. |
| 0:28 | The order appears in the Kitchen queue. The Kitchen confirms, and the ten minutes start. |
| 0:37 | The customer chooses cash and goes to the counter. |
| 0:47 | The Cashier takes the money and confirms. The order is Paid. |
| 0:55 | The Kitchen prepares it and marks it Ready. The system assigns a Waiter. |
| 1:06 | The Waiter brings it to the table and confirms it is served. |
| 1:15 | The customer's phone updates by itself. All six steps are done. |

### Slide 15. Testing (0:40)
We tested in four ways: each rule alone, one whole order from scan to release, several users acting at the same moment on a real MySQL database, and a script clicking through every use case in a browser. The third one matters most, because **double assignment only shows up when many people act at once.**

### Slide 16. Limits and next steps (0:30)
We have three limits. Card and e-wallet payments are simulated, so the next step is a real gateway. Screens ask the server every five seconds; WebSocket could push updates instead. And we tested only on our own machines, so we need a pilot in a real cafe.

### Slide 17. Close (0:15)
Order 1052 is served. Thank you for listening. We are happy to take your questions.

---

## Questions the lecturer may ask

### Workflow and business rules

**1. Why does the Kitchen confirm before the customer pays?**
Because the Kitchen knows whether it can make the order. If the customer paid first and the Kitchen then refused, we would need a refund, and refunds are outside our scope.

**2. What if the customer does not pay within ten minutes?**
The order becomes Cancelled. The scheduler checks regularly, and the server also checks the deadline whenever someone tries to pay, so a late payment is refused even if the scheduler has not run yet.

**3. What if two people at the same table want to order?**
Only the first phone can order; the second sees "Table in use". It is a trade-off: we avoid duplicate orders at one table, but the group must share one phone. A shared cart would be a possible extension.

**4. What if an item sells out after the customer adds it to the cart?**
Availability is checked again on submit, and the customer is asked to remove the item. If it sells out after submission, the order is not changed automatically: the Kitchen rejects it with a reason.
*If pressed:* the review card does not warn the Kitchen about a sold-out item yet. That would be a good improvement.

**5. What if no Waiter is on duty when an order is ready?**
The order stays Ready and unassigned. The scheduler keeps retrying, and it is also assigned as soon as a Waiter signs in.

**6. Could someone photograph the QR code and order from home?**
The code only identifies the table, so technically yes. The Kitchen reviews every order and nothing is made before payment, which limits the damage. Codes that change over time would be a stronger solution.

### Analysis and design

**7. Why is the Manager a generalisation of the Cashier?**
The Manager can do every Cashier use case, so we drew the inheritance instead of repeating the associations. The Manager then adds UC13, UC14 and UC15.

**8. How does Django fit MVC?**
Django calls it Model-Template-View. Templates are our View, Django views with the service functions are our Controller, and the ORM models are our Model.

**9. Why did you not use the State pattern for orders?**
The flow is almost a straight line, so an enumeration and guarded updates are enough. Separate state classes would add code without adding behaviour. With more states or different behaviour in each state, we would reconsider.

**10. Is your code exactly the same as your class diagram?**
The responsibilities match, but the form differs: most controller operations are Django view and service functions, not methods of a class. Slide 11 traces one rule through all the levels.

**11. Why store the item name and price again in `order_items`? Is that not redundant?**
It is deliberate. The current price and the price at the time of ordering are two different facts. Without the copy, changing the menu would change old bills and reports.

### Technical

**12. What if the Cashier confirms at the exact moment the order expires?** *(show slide 18)*
Both change the same row, so the database makes one wait. If the Cashier is first, the order is Paid and the expiry changes nothing. If the expiry is first, the Cashier is told the order is Cancelled.

**13. What if the customer taps Submit twice?**
Each submission carries a unique `request_id`. The second request finds the existing order and returns it, so only one order is created.

**14. Why polling and not WebSocket?**
It is simpler to build and run on one small server, and a delay of up to five seconds is fine in a cafe. The cost is extra requests, so WebSocket is in our future work.

**15. How do you protect the system?**
Passwords are hashed. The server checks the role on every staff page. Forms have CSRF protection. A customer can open only orders from their own visit. After five failed logins, that username is locked for five minutes for that client.

**16. What customer data do you keep?**
Only an optional name and phone number. Only the Manager can see them, and a scheduled job deletes them after seven days.

**17. How many users can it handle?**
We measured 300 read requests per minute with 150 sessions; 95 percent finished within 37 milliseconds. That was on a development server on one machine, so we do not claim it for production.

**18. How do you know there is no double assignment?**
We ran 240 rounds of simultaneous Waiter assignment on MySQL, with no double assignment and no deadlock. In total, 354 automated tests pass.
*Careful:* the 240 rounds are for Waiter assignment, not for payments.

### Questions that can catch us out

**19. Is the payment real?**
No. E-wallet and card are simulated and always succeed. With a real gateway, the order would become Paid only after the gateway confirms the payment.

**20. Your design has a menu cache. Where is it in the code?**
It is a planned optimisation and is not in the first release. Pages read the menu directly from the database, so a change is visible on the next request. The report says this too.

**21. You have a `Notification` class. How does it work?**
The table exists in the design and in the database, but this version does not send notifications. Users see changes through the five-second refresh.

**22. What was the hardest part?**
Simultaneous actions. One example: when several identical "add to cart" requests arrived together, we got duplicate lines above the limit of 20. We fixed it by locking the cart row and added a test on MySQL.

**23. What would you improve first?**
A pilot in a real cafe, because it would show which limits matter in practice. After that, a real payment gateway.

## Useful sentences

- Did not hear: "Sorry, could you repeat the question, please?"
- Need time: "That is a good question. Let me show you the diagram."
- Outside scope: "We left that out on purpose. If we added it, we would start with..."
- Do not know: "We have not tested that case, so I do not want to guess. I would check it by..."
