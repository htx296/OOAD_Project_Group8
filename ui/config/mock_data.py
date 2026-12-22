"""Shared mock data for the UI prototype.

Every screen reads from here so that screenshots are consistent (same items,
tables, order numbers). In the real system these come from the Model package
(M_MenuItem, M_Category, M_Order, M_OrderItem, M_Payment, M_StaffAccount ...).
Prices are integers in VND.
"""

CATEGORIES = [
    {"id": 1, "name": "Coffee", "icon": "bi-cup-hot", "is_active": True},
    {"id": 2, "name": "Tea", "icon": "bi-cup-straw", "is_active": True},
    {"id": 3, "name": "Smoothies", "icon": "bi-droplet-half", "is_active": True},
    {"id": 4, "name": "Pastries", "icon": "bi-cake2", "is_active": True},
    {"id": 5, "name": "Seasonal", "icon": "bi-snow", "is_active": False},
]

MENU_ITEMS = [
    {"id": 101, "category_id": 1, "name": "Vietnamese Iced Milk Coffee", "description": "Robusta drip coffee with condensed milk over ice.", "price": 35000, "is_available": True, "is_active": True, "icon": "bi-cup-hot-fill"},
    {"id": 102, "category_id": 1, "name": "Salted Cream Coffee", "description": "Black coffee topped with a light salted cream foam.", "price": 45000, "is_available": True, "is_active": True, "icon": "bi-cup-hot-fill"},
    {"id": 103, "category_id": 1, "name": "Coconut Coffee", "description": "Blended coconut milk ice with a shot of espresso.", "price": 49000, "is_available": True, "is_active": True, "icon": "bi-cup-hot-fill"},
    {"id": 104, "category_id": 1, "name": "Cappuccino", "description": "Espresso, steamed milk and a thick layer of foam.", "price": 50000, "is_available": False, "is_active": True, "icon": "bi-cup-hot-fill"},
    {"id": 201, "category_id": 2, "name": "Peach Orange Lemongrass Tea", "description": "Black tea with peach slices, orange and lemongrass.", "price": 45000, "is_available": True, "is_active": True, "icon": "bi-cup-straw"},
    {"id": 202, "category_id": 2, "name": "Matcha Latte", "description": "Japanese matcha whisked with fresh milk.", "price": 55000, "is_available": True, "is_active": True, "icon": "bi-cup-straw"},
    {"id": 203, "category_id": 2, "name": "Jasmine Milk Tea", "description": "Jasmine green tea, fresh milk, brown sugar pearls.", "price": 42000, "is_available": True, "is_active": True, "icon": "bi-cup-straw"},
    {"id": 301, "category_id": 3, "name": "Mango Passion Smoothie", "description": "Fresh mango and passion fruit blended with yoghurt.", "price": 52000, "is_available": True, "is_active": True, "icon": "bi-droplet-half"},
    {"id": 302, "category_id": 3, "name": "Avocado Smoothie", "description": "Dak Lak avocado, condensed milk and crushed ice.", "price": 55000, "is_available": False, "is_active": True, "icon": "bi-droplet-half"},
    {"id": 401, "category_id": 4, "name": "Butter Croissant", "description": "Flaky all-butter croissant, baked every morning.", "price": 32000, "is_available": True, "is_active": True, "icon": "bi-cake2"},
    {"id": 402, "category_id": 4, "name": "Tiramisu", "description": "Mascarpone cream layered with coffee-soaked biscuits.", "price": 48000, "is_available": True, "is_active": True, "icon": "bi-cake2-fill"},
    {"id": 501, "category_id": 5, "name": "Pumpkin Spice Latte", "description": "Seasonal latte with pumpkin spice syrup.", "price": 59000, "is_available": True, "is_active": False, "icon": "bi-cup-hot"},
]

# The current customer's table and cart (screens UC01–UC06)
CURRENT_TABLE = {"id": 7, "number": "07", "session_id": "TS-20261219-0007"}
CART = [
    {"item_id": 102, "name": "Salted Cream Coffee", "unit_price": 45000, "quantity": 2, "note": "Less sugar"},
    {"item_id": 301, "name": "Mango Passion Smoothie", "unit_price": 52000, "quantity": 1, "note": ""},
    {"item_id": 401, "name": "Butter Croissant", "unit_price": 32000, "quantity": 1, "note": "Warm it up, please"},
]
PAYMENT_WINDOW_MINUTES = 10   # SystemConfig.paymentWindowMinute (deadline T)

# Orders currently in the system (staff screens). status values = OrderStatus enum.
ORDERS = [
    {"id": 1052, "table": "07", "status": "Pending", "created": "10:42", "total": 174000, "payment_method": None,
     "items": [("Salted Cream Coffee", 2, "Less sugar"), ("Mango Passion Smoothie", 1, ""), ("Butter Croissant", 1, "Warm it up, please")]},
    {"id": 1053, "table": "03", "status": "Pending", "created": "10:44", "total": 90000, "payment_method": None,
     "items": [("Peach Orange Lemongrass Tea", 2, "")]},
    {"id": 1054, "table": "12", "status": "Pending", "created": "10:45", "total": 104000, "payment_method": None,
     "items": [("Matcha Latte", 1, "Oat milk if possible"), ("Tiramisu", 1, "")]},
    {"id": 1049, "table": "05", "status": "Awaiting Payment", "created": "10:36", "total": 84000, "payment_method": "Cash", "deadline_left": "06:12",
     "items": [("Vietnamese Iced Milk Coffee", 1, ""), ("Jasmine Milk Tea", 1, "50% sugar")]},
    {"id": 1050, "table": "09", "status": "Awaiting Payment", "created": "10:38", "total": 145000, "payment_method": "Cash", "deadline_left": "08:47",
     "items": [("Coconut Coffee", 2, ""), ("Butter Croissant", 1, "")]},
    {"id": 1051, "table": "02", "status": "Awaiting Payment", "created": "10:40", "total": 55000, "payment_method": "Cash", "deadline_left": "09:30",
     "items": [("Matcha Latte", 1, "")]},
    {"id": 1046, "table": "11", "status": "Paid", "created": "10:31", "total": 97000, "payment_method": "E-wallet",
     "items": [("Salted Cream Coffee", 1, ""), ("Mango Passion Smoothie", 1, "No ice")]},
    {"id": 1045, "table": "04", "status": "Preparing", "created": "10:28", "total": 132000, "payment_method": "Cash",
     "items": [("Vietnamese Iced Milk Coffee", 2, ""), ("Tiramisu", 1, "")]},
    {"id": 1043, "table": "08", "status": "Ready", "created": "10:21", "total": 90000, "payment_method": "Bank card", "waiter": "Khoa",
     "items": [("Peach Orange Lemongrass Tea", 2, "")]},
    {"id": 1042, "table": "01", "status": "Ready", "created": "10:19", "total": 77000, "payment_method": "Cash", "waiter": "Lan",
     "items": [("Coconut Coffee", 1, ""), ("Butter Croissant", 1, "")]},
    {"id": 1040, "table": "06", "status": "Served", "created": "10:10", "total": 110000, "payment_method": "E-wallet", "waiter": "Lan",
     "items": [("Matcha Latte", 2, "")]},
    {"id": 1038, "table": "10", "status": "Rejected", "created": "10:02", "total": 55000, "payment_method": None, "reason": "Avocado out of stock",
     "items": [("Avocado Smoothie", 1, "")]},
    {"id": 1036, "table": "03", "status": "Cancelled", "created": "09:55", "total": 45000, "payment_method": "Cash", "reason": "Payment deadline expired",
     "items": [("Salted Cream Coffee", 1, "")]},
]

STAFF = [
    {"id": 1, "username": "manager.hoa", "name": "Nguyen Thi Hoa", "role": "Manager", "is_active": True},
    {"id": 2, "username": "cashier.minh", "name": "Tran Van Minh", "role": "Cashier", "is_active": True},
    {"id": 3, "username": "kitchen.tuan", "name": "Le Anh Tuan", "role": "Kitchen", "is_active": True},
    {"id": 4, "username": "kitchen.mai", "name": "Pham Thu Mai", "role": "Kitchen", "is_active": True},
    {"id": 5, "username": "waiter.lan", "name": "Vo Ngoc Lan", "role": "Waiter", "is_active": True},
    {"id": 6, "username": "waiter.khoa", "name": "Dang Minh Khoa", "role": "Waiter", "is_active": True},
    {"id": 7, "username": "waiter.binh", "name": "Bui Thanh Binh", "role": "Waiter", "is_active": False},
]

# Sales report (UC15) — 7-day range 13/12–19/12
SALES_DAILY = [("13/12", 3820000), ("14/12", 4510000), ("15/12", 2960000), ("16/12", 3340000),
               ("17/12", 3710000), ("18/12", 5280000), ("19/12", 4130000)]
TOP_ITEMS = [("Vietnamese Iced Milk Coffee", 92, 3220000), ("Salted Cream Coffee", 78, 3510000),
             ("Peach Orange Lemongrass Tea", 64, 2880000), ("Matcha Latte", 52, 2860000),
             ("Coconut Coffee", 41, 2009000)]

# The current customer's table and cart (screens UC01–UC06)
CURRENT_TABLE = {"id": 7, "number": "07", "session_id": "TS-20261219-0007"}
CART = [
    {"item_id": 102, "name": "Salted Cream Coffee", "unit_price": 45000, "quantity": 2, "note": "Less sugar"},
    {"item_id": 301, "name": "Mango Passion Smoothie", "unit_price": 52000, "quantity": 1, "note": ""},
    {"item_id": 401, "name": "Butter Croissant", "unit_price": 32000, "quantity": 1, "note": "Warm it up, please"},
]
PAYMENT_WINDOW_MINUTES = 10   # SystemConfig.paymentWindowMinute (deadline T)

# Orders currently in the system (staff screens). status values = OrderStatus enum.
ORDERS = [
    {"id": 1052, "table": "07", "status": "Pending", "created": "10:42", "total": 174000, "payment_method": None,
     "items": [("Salted Cream Coffee", 2, "Less sugar"), ("Mango Passion Smoothie", 1, ""), ("Butter Croissant", 1, "Warm it up, please")]},
    {"id": 1053, "table": "03", "status": "Pending", "created": "10:44", "total": 90000, "payment_method": None,
     "items": [("Peach Orange Lemongrass Tea", 2, "")]},
    {"id": 1054, "table": "12", "status": "Pending", "created": "10:45", "total": 104000, "payment_method": None,
     "items": [("Matcha Latte", 1, "Oat milk if possible"), ("Tiramisu", 1, "")]},
    {"id": 1049, "table": "05", "status": "Awaiting Payment", "created": "10:36", "total": 84000, "payment_method": "Cash", "deadline_left": "06:12",
     "items": [("Vietnamese Iced Milk Coffee", 1, ""), ("Jasmine Milk Tea", 1, "50% sugar")]},
    {"id": 1050, "table": "09", "status": "Awaiting Payment", "created": "10:38", "total": 145000, "payment_method": "Cash", "deadline_left": "08:47",
     "items": [("Coconut Coffee", 2, ""), ("Butter Croissant", 1, "")]},
    {"id": 1051, "table": "02", "status": "Awaiting Payment", "created": "10:40", "total": 55000, "payment_method": "Cash", "deadline_left": "09:30",
     "items": [("Matcha Latte", 1, "")]},
    {"id": 1046, "table": "11", "status": "Paid", "created": "10:31", "total": 97000, "payment_method": "E-wallet",
     "items": [("Salted Cream Coffee", 1, ""), ("Mango Passion Smoothie", 1, "No ice")]},
    {"id": 1045, "table": "04", "status": "Preparing", "created": "10:28", "total": 132000, "payment_method": "Cash",
     "items": [("Vietnamese Iced Milk Coffee", 2, ""), ("Tiramisu", 1, "")]},
    {"id": 1043, "table": "08", "status": "Ready", "created": "10:21", "total": 90000, "payment_method": "Bank card", "waiter": "Khoa",
     "items": [("Peach Orange Lemongrass Tea", 2, "")]},
    {"id": 1042, "table": "01", "status": "Ready", "created": "10:19", "total": 77000, "payment_method": "Cash", "waiter": "Lan",
     "items": [("Coconut Coffee", 1, ""), ("Butter Croissant", 1, "")]},
    {"id": 1040, "table": "06", "status": "Served", "created": "10:10", "total": 110000, "payment_method": "E-wallet", "waiter": "Lan",
     "items": [("Matcha Latte", 2, "")]},
    {"id": 1038, "table": "10", "status": "Rejected", "created": "10:02", "total": 55000, "payment_method": None, "reason": "Avocado out of stock",
     "items": [("Avocado Smoothie", 1, "")]},
    {"id": 1036, "table": "03", "status": "Cancelled", "created": "09:55", "total": 45000, "payment_method": "Cash", "reason": "Payment deadline expired",
     "items": [("Salted Cream Coffee", 1, "")]},
]

STAFF = [
    {"id": 1, "username": "manager.hoa", "name": "Nguyen Thi Hoa", "role": "Manager", "is_active": True},
    {"id": 2, "username": "cashier.minh", "name": "Tran Van Minh", "role": "Cashier", "is_active": True},
    {"id": 3, "username": "kitchen.tuan", "name": "Le Anh Tuan", "role": "Kitchen", "is_active": True},
    {"id": 4, "username": "kitchen.mai", "name": "Pham Thu Mai", "role": "Kitchen", "is_active": True},
    {"id": 5, "username": "waiter.lan", "name": "Vo Ngoc Lan", "role": "Waiter", "is_active": True},
    {"id": 6, "username": "waiter.khoa", "name": "Dang Minh Khoa", "role": "Waiter", "is_active": True},
    {"id": 7, "username": "waiter.binh", "name": "Bui Thanh Binh", "role": "Waiter", "is_active": False},
]

# Sales report (UC15) — 7-day range 13/12–19/12
SALES_DAILY = [("13/12", 3820000), ("14/12", 4510000), ("15/12", 2960000), ("16/12", 3340000),
               ("17/12", 3710000), ("18/12", 5280000), ("19/12", 4130000)]


def vnd(amount):
    """Format an integer amount as Vietnamese currency, e.g. 174000 -> '174,000 ₫'."""
    return f"{amount:,} ₫"


# ---- Added by Agent C (manager screens) ----
# Revenue by payment method for the 7-day report range (sums to sum(SALES_DAILY) = 27,750,000)
PAYMENT_SPLIT = [("Cash", 11100000), ("E-wallet", 10360000), ("Bank card", 6290000)]
# Menu items that already appear in at least one order (cannot be hard-deleted, only deactivated)
ORDERED_ITEM_IDS = {101, 102, 103, 104, 201, 202, 203, 301, 302, 401, 402}
# Orders counted in the 7-day report
REPORT_ORDERS = {"orders": 412, "served": 389}


# ---- Added by round 3: older orders for the History date filter (orders above are all "today", 2026-12-19) ----
def _past(id_, date, table, status, created, total, method, items, **extra):
    return {"id": id_, "date": date, "table": table, "status": status, "created": created, "total": total,
            "payment_method": method, "items": items, **extra}


HISTORY_PAST = [
    _past(1034, "2026-12-18", "04", "Served", "20:41", 97000, "E-wallet", [("Salted Cream Coffee", 1, ""), ("Mango Passion Smoothie", 1, "")], waiter="Lan"),
    _past(1033, "2026-12-18", "08", "Served", "19:55", 135000, "Bank card", [("Matcha Latte", 1, ""), ("Tiramisu", 1, ""), ("Peach Orange Lemongrass Tea", 1, "")], waiter="Khoa"),
    _past(1032, "2026-12-18", "02", "Cancelled", "18:30", 45000, "Cash", [("Salted Cream Coffee", 1, "")], reason="Payment deadline expired"),
    _past(1031, "2026-12-18", "06", "Served", "15:12", 84000, "Cash", [("Vietnamese Iced Milk Coffee", 1, ""), ("Jasmine Milk Tea", 1, "")], waiter="Lan"),
    _past(1030, "2026-12-18", "11", "Served", "09:20", 64000, "Cash", [("Butter Croissant", 2, "")], waiter="Khoa"),
    _past(1029, "2026-12-17", "05", "Served", "21:05", 110000, "E-wallet", [("Matcha Latte", 2, "")], waiter="Lan"),
    _past(1028, "2026-12-17", "09", "Rejected", "17:48", 55000, None, [("Avocado Smoothie", 1, "")], reason="Avocado out of stock"),
    _past(1027, "2026-12-17", "03", "Served", "16:10", 148000, "Bank card", [("Coconut Coffee", 2, ""), ("Tiramisu", 1, "")], waiter="Khoa"),
    _past(1026, "2026-12-17", "07", "Served", "10:32", 70000, "Cash", [("Vietnamese Iced Milk Coffee", 2, "")], waiter="Lan"),
    _past(1025, "2026-12-16", "01", "Served", "20:15", 93000, "E-wallet", [("Cappuccino", 1, ""), ("Tiramisu", 1, "")], waiter="Lan"),
    _past(1024, "2026-12-16", "10", "Served", "14:02", 52000, "Bank card", [("Mango Passion Smoothie", 1, "")], waiter="Khoa"),
    _past(1023, "2026-12-16", "04", "Cancelled", "11:40", 90000, "Cash", [("Peach Orange Lemongrass Tea", 2, "")], reason="Payment deadline expired"),
    _past(1022, "2026-12-16", "12", "Served", "08:50", 77000, "Cash", [("Coconut Coffee", 1, ""), ("Butter Croissant", 1, "")], waiter="Lan"),
    _past(1021, "2026-12-15", "06", "Served", "19:22", 126000, "E-wallet", [("Salted Cream Coffee", 2, ""), ("Butter Croissant", 1, ""), ("Jasmine Milk Tea", 1, "")], waiter="Khoa"),
    _past(1020, "2026-12-15", "02", "Served", "13:18", 55000, "Cash", [("Matcha Latte", 1, "")], waiter="Lan"),
    _past(1019, "2026-12-15", "08", "Served", "09:05", 35000, "Cash", [("Vietnamese Iced Milk Coffee", 1, "")], waiter="Khoa"),
]


# ---- R3-UI ----
CONTACT_RETENTION_DAYS = 7      # optional name/phone anonymised 7 days after the order
TABLE_LOCK_TIMEOUT_MINUTES = 120  # sessionTimeout: safety net, lock released after 2 h idle; normally the Cashier releases the table (UC12)


# ---- R6-P4: orders of the 7-day report that are not Served (412 - 389 = 23) ----
REPORT_STATUS_OTHER = [("Pending", 3), ("Awaiting Payment", 3), ("Paid", 3), ("Preparing", 2), ("Ready", 2),
                       ("Rejected", 4), ("Cancelled", 6)]
