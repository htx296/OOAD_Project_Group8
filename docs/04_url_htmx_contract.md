# URL, HTMX & Enum Contract (`ui/`) — `MVP-01`

**Dự án:** QR Code-Based Dine-In Cafe Ordering System (OOAD Project – Group 8)  
**Task:** `MVP-01` (theo [03_mvp_code_logic_plan.md](03_mvp_code_logic_plan.md))  
**Phạm vi:** `REQ-01..REQ-16` — Tài liệu contract dùng chung cho nhánh BE (`MVP-02..MVP-09`, `MVP-12`, `MVP-13`) và FE (`MVP-10`).  
**Trạng thái:** Đã chốt quyết định review (chờ chốt đối chiếu schema `.docx` cho `MVP-02`) — *chưa sửa code runtime ở task này*.

---

## 1. Quy ước chung

- **URL naming:** `<app_name>:<snake_case>`. Partial endpoints dùng hậu tố `_partial` hoặc path `/list/`, `/board/`, `/body/`, `/tracker/`.
- **CSRF cho HTMX:** [base.html](../ui/templates/base.html) gắn sẵn `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'` trên `<body>`. Mọi endpoint thay đổi dữ liệu dùng `POST` + `@require_POST`.
- **Double-submit guard:** Nút submit dùng `data-loading-text` và/hoặc `hx-disabled-elt="this"`.
- **Toast / Flash:**
  - Customer: `customer/partials/toast.html` (`hx-swap-oob="beforeend:#toast-region"`), context `toast_msg`, tùy chọn `undo_url`.
  - Staff: `staff/partials/flash.html` (`hx-swap-oob="innerHTML:#flash-region"`), context `flash`, `flash_type` (`"success"` mặc định, `"danger"`, `"secondary"`).
- **Confirm modal (Staff):** Phần tử HTMX mang `data-confirm`, tùy chọn `data-confirm-title`, `data-confirm-label` (xử lý tập trung tại [base_staff.html](../ui/templates/staff/base_staff.html)).
- **Time zone & định dạng tiền:** `Asia/Ho_Chi_Minh` (`UTC+7`), tiền tệ VND lưu số nguyên dương (`PositiveIntegerField`), render qua filter `|vnd`.

---

## 2. Enum chuẩn hóa (dùng nhất quán từ `MVP-02`)

### 2.1. `OrderStatus`
| Value (DB) | Ý nghĩa | Trạng thái cuối (`is_terminal`) |
|---|---|---|
| `Pending` | Khách vừa gửi đơn, chờ Kitchen duyệt | Không |
| `Awaiting Payment` | Kitchen đã Confirm, đang đếm ngược `payment_deadline` | Không |
| `Paid` | Đã thanh toán (non-cash thành công hoặc Cashier xác nhận tiền mặt) | Không |
| `Preparing` | Kitchen đang pha chế | Không |
| `Ready` | Pha chế xong, chờ Waiter mang ra bàn | Không |
| `Served` | Waiter đã giao bàn | Có |
| `Rejected` | Kitchen từ chối từ `Pending` (kèm `rejection_reason`) | Có |
| `Cancelled` | Quá hạn `payment_deadline` từ `Awaiting Payment` | Có |

Chuyển trạng thái hợp lệ (MVP):
- `Pending` → `Awaiting Payment` (Kitchen Confirm)
- `Pending` → `Rejected` (`TODO Phase 2: BL-02`)
- `Awaiting Payment` → `Paid` (Non-cash stub / Cashier Confirm Cash)
- `Awaiting Payment` → `Cancelled` (Lazy-expire khi `now >= payment_deadline`; `TODO Phase 2: BL-01` APScheduler)
- `Paid` → `Preparing` → `Ready` → `Served`

### 2.2. `PaymentMethod` & Mapping UI → DB
| Radio value (FE hiện tại) | Value (DB) | Nhãn hiển thị |
|---|---|---|
| `"cash"` | `"CASH"` | Cash |
| `"ewallet"` | `"EWALLET"` | E-wallet |
| `"card"` | `"BANK_CARD"` | Bank card |

```python
PAYMENT_METHOD_MAP = {
    "cash": "CASH",
    "ewallet": "EWALLET",
    "card": "BANK_CARD",
}
```
> *Đã chốt:* Giữ radio value `cash`/`ewallet`/`card` ở FE (`payment.html`) rồi map ở BE qua `PAYMENT_METHOD_MAP` (ít sửa JS, giảm rủi ro vỡ UI).

### 2.3. `PaymentStatus`
- `"Pending"` — đã tạo/chọn `CASH`, chờ Cashier xác nhận tại quầy.
- `"Success"` — đã thanh toán thành công (non-cash hoặc Cashier xác nhận `CASH`).
- `"Cancelled"` — đơn hết hạn `payment_deadline` khi thanh toán đang `Pending`.
- *(Dự phòng Phase 2/3 nếu có mô phỏng lỗi cổng thanh toán: `"Failed"`)*

### 2.4. `ServiceEventStatus` (suy diễn — **không** có cột `status` trên bảng `service_events`)
- `"Unassigned"` — `waiter_id IS NULL` (đơn `Ready` chưa có Waiter on-duty nhận).
- `"Assigned"` — `waiter_id IS NOT NULL AND served_at IS NULL` (conditional update `WHERE waiter_id IS NULL AND served_at IS NULL`).
- `"Served"` — `served_at IS NOT NULL` (Waiter đã xác nhận giao bàn).

### 2.5. `RoleName`
- `"Kitchen"`, `"Cashier"`, `"Waiter"`, `"Manager"` *(Manager kế thừa toàn bộ quyền của Cashier trên `/staff/cashier*` và `/staff/history*`)*.

### 2.6. `TableStatus`
- `"Available"`, `"Inactive"` *(không tự chuyển sang Occupied; trạng thái đang có khách ngồi quản lý qua `table_sessions.is_active`)*.

---

## 3. Contract URL & HTMX — App `ordering` (prefix `/`)

| URL pattern | Name | Method | Task đổi | Auth/Session | Request / Params | Response / HTMX Contract |
|---|---|---|---|---|---|---|
| `t/<str:table_token>/` | `ordering:scan` | `GET` | `MVP-06`, `MVP-12` | Public | `table_token` | `302` → `ordering:menu` (MVP; `TODO Phase 2: BL-07` bật lại `ordering:contact`), set cookies `table_session`, `device_token`. Nếu bàn bị khóa bởi thiết bị khác → `302` → `ordering:table_in_use`. |
| `contact/` | `ordering:contact` | `GET`, `POST` | `TODO Phase 2 (BL-07)` | `@require_table_session` (`MVP-13`) | `name`, `phone` (optional) | Render `customer/contact.html` / `302` → `ordering:menu`. |
| `table-in-use/` | `ordering:table_in_use` | `GET` | `MVP-12` | Public | `?table=<number>` (tùy chọn) | Render `customer/table_in_use.html`. |
| `menu/` | `ordering:menu` | `GET` | `MVP-06`, `MVP-13` | `@require_table_session` | `?cat=<int>&q=<str>` | Render `customer/menu.html` (`groups`, `categories`, `active_cat`, `q`, `cart_count`, `cart_total`). |
| `menu/item/<int:item_id>/` | `ordering:item_detail` | `GET` | `MVP-06`, `MVP-13` | `@require_table_session` | `item_id`, `?qty=<int>&note=<str>` | Render `customer/item_detail.html` (`item`, `category`, `qty`, `note`). |
| `cart/` | `ordering:cart` | `GET` | `MVP-06`, `MVP-07`, `MVP-13` | `@require_table_session` | — | Render `customer/cart.html` (kèm `request_id` UUID cho `submit_bar.html`). |
| `cart/add/<int:item_id>/` | `ordering:cart_add` | `POST` | `MVP-06`, `MVP-13` | `@require_table_session` | `quantity` (1..20), `note` (<=255) | HTMX (`HX-Request`): render `customer/partials/cart_bar.html` (+ OOB `toast.html`). Non-HTMX: `302` → `ordering:menu`. |
| **`cart/update/<int:cart_item_id>/`** *(đổi từ `<int:item_id>/`)* | `ordering:cart_update` | `POST` | `MVP-06`, `MVP-10`, `MVP-13` | `@require_table_session` | `delta` (`-1`/`1`) hoặc `note` (<=255) | Render `customer/partials/cart_body.html` (`#cart-body`, `outerHTML`, OOB `submit_bar.html`). |
| **`cart/remove/<int:cart_item_id>/`** *(đổi từ `<int:item_id>/`)* | `ordering:cart_remove` | `POST` | `MVP-06`, `MVP-10`, `MVP-13` | `@require_table_session` | `cart_item_id` | Render `customer/partials/cart_body.html` (`#cart-body`, `outerHTML`, OOB `submit_bar.html` + `toast.html`). |
| `cart/restore/` | `ordering:cart_restore` | `POST` | `MVP-06` (`TODO Phase 3: BL-12`) | `@require_table_session` | — | MVP: no-op, trả lại `customer/partials/cart_body.html`. |
| `cart/submit/` | `ordering:cart_submit` | `POST` | `MVP-07`, `MVP-10`, `MVP-13` | `@require_table_session` | `request_id` (hidden input) | Thành công (hoặc idempotent hit): `302` → `ordering:status_order(order_id)`. Lỗi (giỏ trống / món hết hàng): render lại `customer/cart.html` kèm `error_msg`. |
| `order/<int:order_id>/pay/` | `ordering:payment` | `GET`, `POST` | `MVP-08`, `MVP-13` | `@require_table_session` + sở hữu đơn | `POST`: `method` (`cash`/`ewallet`/`card`) | `GET`: render `customer/payment.html` (lazy-expire nếu quá hạn). `POST`: `302` → `ordering:status_order(order_id)`. Đơn của phiên khác → `404`. |
| `order/<int:order_id>/status/` | `ordering:status_order` | `GET` | `MVP-09`, `MVP-10`, `MVP-13` | `@require_table_session` + sở hữu đơn | `order_id` | Render `customer/status.html` (kèm `tracker.html`). Đơn của phiên khác → `404`. |
| `order/<int:order_id>/status/tracker/` | `ordering:status_tracker` | `GET` | `MVP-09`, `MVP-10`, `MVP-13` | `@require_table_session` + sở hữu đơn | `order_id` | Render `customer/partials/tracker.html` (`#tracker`, `outerHTML`, poll `every 5s` **chỉ khi `not is_terminal`**). |
| `order/status/` | `ordering:status` | `GET` | `MVP-09`, `MVP-13` | `@require_table_session` | — | Hiển thị đơn mới nhất của `table_session` (nếu chưa có → `empty=True`). |

> *Bắt buộc ở `MVP-13`:* Mọi endpoint nhận `order_id` phải truy vấn `get_object_or_404(Order, id=order_id, table_session=request.table_session)`.

---

## 4. Contract URL & HTMX — App `staff` (prefix `/staff/`)

| URL pattern | Name | Method | Task đổi | Allowed Roles | HTMX Target / Swap / Trigger | Response / Ghi chú |
|---|---|---|---|---|---|---|
| `login/` | `staff:login` | `GET`, `POST` | `MVP-05` | Public | Form chuẩn | `POST` đúng: tạo `StaffSession`, set cookie `staff_session_token`, `302` về home theo role. Sai: render lại `staff/login.html` (`error=True`). |
| `logout/` *(thêm mới)* | `staff:logout` | `POST` | `MVP-05` | Any authenticated (hoặc redirect login) | Form POST từ 3 nút Log Out | Vô hiệu hóa `StaffSession.is_valid=False`, xóa cookie `staff_session_token`, `302` → `staff:login`. |
| `kitchen/queue/` | `staff:kitchen_queue` | `GET` | `MVP-05`, `MVP-07`, `MVP-10` | `Kitchen` | `#queue-list` poll `every 5s [!document.querySelector('#rejectModal.show')]` | Render `staff/kitchen_queue.html`. |
| `kitchen/queue/list/` | `staff:kitchen_queue_partial` | `GET` | `MVP-05`, `MVP-07` | `Kitchen` | `#queue-list`, `innerHTML` | Render `staff/partials/queue_list.html`. |
| `kitchen/queue/<int:order_id>/confirm/` | `staff:kitchen_confirm` | `POST` | `MVP-05`, `MVP-07` | `Kitchen` | `#queue-list`, `innerHTML` | Atomic `Pending → Awaiting Payment`, set `payment_deadline`, render `queue_list.html` + OOB `flash.html`. |
| `kitchen/queue/reject/` | `staff:kitchen_reject` | `POST` | `MVP-05` (`TODO Phase 2: BL-02`) | `Kitchen` | `#queue-list`, `innerHTML` | MVP: gắn `@staff_required("Kitchen")`; logic Reject DB ở Phase 2. |
| `kitchen/prep/` | `staff:kitchen_prep` | `GET` | `MVP-05`, `MVP-09` | `Kitchen` | `#prep-board` poll `every 5s` | Render `staff/kitchen_prep.html`. |
| `kitchen/prep/board/` | `staff:kitchen_prep_partial` | `GET` | `MVP-05`, `MVP-09` | `Kitchen` | `#prep-board`, `innerHTML` | Render `staff/partials/prep_board.html`. |
| `kitchen/prep/<int:order_id>/advance/` | `staff:kitchen_prep_advance` | `POST` | `MVP-05`, `MVP-09` | `Kitchen` | `#prep-board`, `innerHTML` | Gửi kèm `expected` (trạng thái trên thẻ vừa bấm; lệch thì không đổi). `Paid → Preparing` hoặc `Preparing → Ready` (+ tạo `ServiceEvent` & auto-assign Waiter). Render `prep_board.html` + OOB `flash.html`. |
| `kitchen/availability/` | `staff:availability` | `GET` | `MVP-05` (`TODO Phase 2: BL-03`) | `Kitchen` | — | MVP: gắn `@staff_required("Kitchen")`. |
| `kitchen/availability/list/` | `staff:availability_list` | `GET` | `MVP-05` (`TODO Phase 2: BL-03`) | `Kitchen` | — | MVP: gắn `@staff_required("Kitchen")`. |
| `kitchen/availability/<int:item_id>/toggle/` | `staff:availability_toggle` | `POST` | `MVP-05` (`TODO Phase 2: BL-03`) | `Kitchen` | — | MVP: gắn `@staff_required("Kitchen")`. |
| `cashier/` | `staff:cashier` | `GET` | `MVP-05`, `MVP-08`, `MVP-10` | `Cashier`, `Manager` | `#cashier-body` poll `every 15s [!document.querySelector('#cashModal.show')]` *(giữ nguyên từ `cashier.html`)* | Render `staff/cashier.html`. |
| `cashier/body/` | `staff:cashier_partial` | `GET` | `MVP-05`, `MVP-08` | `Cashier`, `Manager` | `#cashier-body`, `innerHTML` (`hx-include="#cash-search"`) | Render `staff/partials/cashier_body.html`. |
| `cashier/<int:order_id>/confirm/` | `staff:cashier_confirm` | `POST` | `MVP-05`, `MVP-08` | `Cashier`, `Manager` | `#cashier-body`, `innerHTML` | TX `select_for_update`: check deadline, `CASH` → `Success`, `Order` → `Paid`. Render `cashier_body.html` + OOB `flash.html`. |
| `history/` | `staff:history` | `GET` | `MVP-05`, `MVP-10`, `MVP-12` | `Cashier`, `Manager` | Full page | Bỏ `?as=manager`; MVP-12 đọc đơn hôm nay + `table_locked` từ DB (`TODO Phase 2: BL-08` bộ lọc nâng cao). |
| **`history/release/<int:table_id>/`** *(đổi từ `<str:table>/`)* | `staff:release_table` | `POST` | `MVP-05`, `MVP-10`, `MVP-12` | `Cashier`, `Manager` | `hx-swap="none"` | Đóng `TableSession` active cho `table_id`; trả `204` + header `HX-Redirect` về `staff:history` (giữ querystring `qs`). |
| `history/<int:order_id>/` | `staff:history_detail` | `GET` | `MVP-05` (`TODO Phase 2: BL-08`) | `Cashier`, `Manager` | Full page | MVP: gắn `@staff_required("Cashier", "Manager")`, dùng `request.staff_user`. |
| `waiter/tasks/` | `staff:waiter_tasks` | `GET` | `MVP-05`, `MVP-09` | `Waiter` | `#task-list` poll `every 5s` | Render `staff/waiter_tasks.html`. |
| `waiter/tasks/list/` | `staff:waiter_tasks_partial` | `GET` | `MVP-05`, `MVP-09` | `Waiter` | `#task-list`, `innerHTML` | Render `staff/partials/waiter_list.html`. |
| `waiter/tasks/<int:order_id>/serve/` | `staff:waiter_serve` | `POST` | `MVP-05`, `MVP-09` | `Waiter` | `#task-list`, `innerHTML` | Chỉ Waiter được gán (`ev.waiter_id == request.staff_user.id`) mới mark `Served`. Render `waiter_list.html` + `flash`. |

---

## 5. App `management` (prefix `/staff/manage/`) & `healthz/`

- **App `management`:** Giữ nguyên toàn bộ URL trong [ui/management/urls.py](../ui/management/urls.py). Trong MVP chỉ gắn `@staff_required("Manager")` ở `MVP-05` và sửa `staff_context(request, ...)` (`TODO Phase 2: BL-05/BL-06/BL-09`).
- **Health check (`MVP-03`):** `GET /healthz/` → `200 OK` JSON `{"status": "ok"}` (hoặc `503` nếu `SELECT 1` trên DB lỗi).

---

## 6. Contract Lỗi, Auth Failure & Cookies

### 6.1. Cookies
| Cookie | Scope | Thuộc tính | Mục đích |
|---|---|---|---|
| `staff_session_token` | `/staff/*` | `HttpOnly`, `SameSite=Lax`, `Secure=not DEBUG` | Khóa phiên (`staff_sessions.session_id`) |
| `table_session` | `/` | `HttpOnly`, `SameSite=Lax`, `Secure=not DEBUG` | ID bản ghi `table_sessions` đang active |
| `device_token` | `/` | `HttpOnly`, `SameSite=Lax`, `Secure=not DEBUG`, `max_age=7200` | Đối chiếu `table_sessions.locked_by` chống chiếm bàn & IDOR |

### 6.2. Xử lý lỗi Auth / Permission / Session
- **Staff chưa đăng nhập / session hết hạn hoặc `is_active=False`:**
  - Nếu có header `HX-Request: true` → trả `HttpResponse(status=204, headers={"HX-Redirect": reverse("staff:login")})` (tránh nhét nguyên trang HTML login vào vùng partial).
  - Request thường → `302` → `reverse("staff:login")`.
- **Staff sai vai trò:** `HttpResponse("Forbidden", status=403)`.
- **Customer thiếu/hết hạn `table_session` hoặc lệch `device_token` (`MVP-13`):**
  - Request trang thường → hiển thị trang thông báo nhẹ yêu cầu quét lại QR (tái sử dụng style `table_in_use.html`).
  - Request HTMX (`HX-Request: true`, ví dụ `status_tracker`, `cart_*`) → trả `HttpResponse(status=204, headers={"HX-Redirect": <url trang thông báo>})` để dừng polling.
- **Customer truy cập `order_id` không thuộc `table_session` hiện tại:** `404`.
- **Lỗi input validation:** Không nuốt exception; trả `400` hoặc render lại fragment kèm thông báo lỗi rõ ràng (`error_msg` / `flash_type="danger"`).

---

## 7. Contract Context Template cần bảo toàn / bổ sung

1. **Staff order dict shape (`_serialize_order_for_staff(order)` trong `staff/services.py`):**
   Giữ nguyên các key để tái sử dụng [queue_list.html](../ui/templates/staff/partials/queue_list.html), [prep_card_head.html](../ui/templates/staff/partials/prep_card_head.html), [prep_board.html](../ui/templates/staff/partials/prep_board.html), [cashier_body.html](../ui/templates/staff/partials/cashier_body.html), [waiter_list.html](../ui/templates/staff/partials/waiter_list.html):
   - `id`, `table` (chuỗi `"01"`..`"10"`), `table_id` (int, dùng cho `release_table`), `status`, `created` (`"HH:MM"`), `wait_min` (int), `items` (list tuple `(name, qty, note)`), `item_count` (int), `total` (int VND), `summary` (str), `deadline_secs` (int), `deadline_left` (`"MM:SS"`), `ready_ago` (int), `waiter` (str hoặc `"Unassigned"`).
2. **`ui/config/nav.py`:** `staff_context(request, active_nav, **extra)` (đổi từ `role`), lấy `user` từ `request.staff_user`.
3. **`submit_bar.html` (`MVP-10`):** cần `request_id` (UUID string) cho `<input type="hidden" name="request_id" value="{{ request_id }}">`.
4. **`cart_body.html` (`MVP-10`):** đổi `l.item_id` → `l.id` (ID của `CartItem`) ở `cart_remove`, `cart_update`, `id="note-{{ l.id }}"`; hiển thị `error_msg`; nâng `maxlength="255"`.
5. **`tracker.html` (`MVP-10`):** cần `is_terminal` (`bool`), `cancelled` (`bool`), `rejected` (`bool`), `can_pay` (`bool`), `cash_pending` (`bool`); chỉ gắn `hx-trigger="every 5s"` khi `not is_terminal`; bổ sung nút **"Pay Now"** trỏ `{% url 'ordering:payment' order_id %}` khi `order.status == "Awaiting Payment"`.
6. **`status.html` (`MVP-10`):** chỉ hiển thị dòng `Paid by {{ payment_method }}` khi đã có `payment_method`.
7. **`history.html` (`MVP-10`, `MVP-12`):** đổi `o.table` → `o.table_id` trong `{% url 'staff:release_table' o.table_id %}`; đổi default cứng `'2026-12-19'` thành `today_iso`.

---

## 8. Ghi chú đối chiếu code thực tế

1. **`item_detail.html` (`MVP-10`):** Đã chốt nâng `maxlength="200"` → `255` đồng bộ với [cart_body.html](../ui/templates/customer/partials/cart_body.html) và DB.
2. **`staff_context` & `base_staff.html` / `base_waiter.html`:** Chú ý `ui/templates/staff/base_staff.html` (2 chỗ: sidebar desktop + offcanvas mobile) và `base_waiter.html` (1 chỗ: header) đều đang là `<a href="{% url 'staff:login' %}">` — cả 3 chỗ sẽ chuyển sang `<form method="post" action="{% url 'staff:logout' %}">` ở `MVP-05`.
3. **Git repository & `.venv`:** Đã khởi tạo `git init` tại root `OOAD_Project_Group8` và `.venv` trong `ui/` (chỉ có sẵn `Python 3.14.2` trên máy, chưa có MySQL 8 local nên tạm dùng SQLite fallback ở `MVP-02`).

---

## 9. Quyết định đã chốt (theo review sau `MVP-01`)

1. **Nút `"Pay Now"` trên `tracker.html` (`MVP-10`):** ✅ Bổ sung khi `order.status == "Awaiting Payment"`.
2. **Giá trị radio `method` ở `payment.html` (`MVP-08`):** ✅ Giữ `cash`/`ewallet`/`card` ở FE, map qua `PAYMENT_METHOD_MAP` ở BE.
3. **Màn hình `history` trong MVP (`MVP-12`):** ✅ Chỉ nối query cơ bản (đơn hôm nay + `table_locked` từ DB) để `Release table` chạy thật; bộ lọc nâng cao để sang `BL-08`.
4. **Phiên bàn hết hạn/bị Release (`MVP-13`):** ✅ Trang thông báo nhẹ yêu cầu quét lại QR (style `table_in_use.html`); request HTMX trả `204` + `HX-Redirect` về trang đó để dừng polling.
5. **Đối chiếu `report/Group8_Final_Report.docx` (`MVP-02`):** ✅ Đã trích XML 14 bảng & 9 indexes — giữ nguyên quyết định bỏ `orders.assigned_waiter_id` và timeout khóa bàn **2 giờ**. Đang chờ chốt phương án map chi tiết cột/kiểu dữ liệu khác biệt giữa `.docx` và `03_mvp_code_logic_plan.md`.
6. **`item_detail.html` (`MVP-10`):** ✅ Nâng `maxlength="200"` → `255` đồng bộ với `cart_body.html` và DB.
