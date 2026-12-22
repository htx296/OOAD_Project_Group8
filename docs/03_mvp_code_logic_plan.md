# Giai đoạn 3: Plan Logic Chi Tiết Code MVP (`ui/`)

**Dự án:** QR Code-Based Dine-In Cafe Ordering System (OOAD Project – Group 8)  
**Trạng thái:** Chờ duyệt plan trước khi viết code  
**Phạm vi:** 15 task MVP (`MVP-01` → `MVP-15`), refactor trực tiếp trên project Django 5.2 trong `ui/`. Các hạng mục Phase 2 & Phase 3 chỉ ghi `TODO`.

---

## Bước 1: Khảo sát Codebase (`ui/`)

### 1.1. Cấu trúc project & kiến trúc hiện tại
- **Framework:** Django 5.2.20 (`ui/requirements.txt` chỉ có `Django==5.2.20`, `asgiref==3.14.0`, `sqlparse==0.6.1`).
- **3 Django apps trong `ui/config/settings.py`:**
  - `ordering` (prefix `/`): luồng khách hàng quét QR (`ui/ordering/urls.py`, `views.py`, `models.py` rỗng, `tests.py` rỗng, `templatetags/cafe.py`).
  - `staff` (prefix `/staff/`): Login, Kitchen, Cashier, History, Waiter (`ui/staff/urls.py`, `views.py`, `models.py` rỗng, `tests.py` rỗng).
  - `management` (prefix `/staff/manage/`): Menu, Accounts, Reports cho Manager (`ui/management/urls.py`, `views.py`, `models.py` rỗng, `tests.py` rỗng — *chỉ đụng phần RBAC ở MVP, CRUD thuộc Phase 2*).
- **Kiến trúc hiện tại:** Function-Based Views (FBV) kết hợp HTMX partial rendering + Bootstrap 5.3 + Bootstrap Icons + Chart.js (đều đã vendor sẵn trong `ui/static/vendor/`). Không có service layer hay database thật (`DATABASES['default']` đang dùng `sqlite3`, 3 file `models.py` rỗng, toàn bộ trạng thái nằm ở 3 bản copy in-memory tách biệt từ `ui/config/mock_data.py`). *(Hiện trạng lúc lập kế hoạch; `mock_data.py` nay đã xóa.)*

### 1.2. Convention & Pattern đã xác minh trong code
- **Đặt tên:**
  - URL name: `app_name:snake_case` (`ordering:cart_add`, `staff:kitchen_confirm`), partial URL có hậu tố `_partial` hoặc `/list/`, `/board/`, `/body/`, `/tracker/`.
  - View helpers nội bộ dùng tiền tố `_` (`_ctx`, `_totals`, `_enrich`, `_by_status`, `_badges`, `_queue_ctx`, `_prep_ctx`, `_cashier_ctx`, `_waiter_ctx`).
  - Template: shell chung `base.html`, `customer/base_customer.html`, `staff/base_staff.html`, `staff/base_waiter.html`; fragment HTMX đặt trong `partials/`.
- **Xử lý lỗi & CSRF/HTMX:**
  - `ui/templates/base.html` gắn sẵn `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'` trên `<body>`, lắng nghe `htmx:responseError` và `htmx:sendError` để bật `window.showToast(..., 'error')`, và khóa nút double-submit với attribute `data-loading-text`.
  - `ui/templates/staff/base_staff.html` có sẵn confirm modal chung cho mọi phần tử mang `data-confirm` trên HTMX (`htmx:confirm`).
  - View POST dùng decorator `@require_POST`; một số chỗ trả `HttpResponse(status=400)` hoặc `Http404`, flash message đẩy qua `partials/flash.html` (HTMX OOB) hoặc `partials/toast.html`.
- **Logging, Transaction, Test:**
  - `LOGGING` chưa cấu hình trong `ui/config/settings.py`.
  - `transaction.atomic()` chưa dùng ở đâu (do chưa có DB).
  - `ordering/tests.py`, `staff/tests.py` đều rỗng (`# Create your tests here.`).
- **Tài liệu/file chưa đọc trực tiếp (`[CHƯA XÁC MINH]`):**
  - Chi tiết từng cột/kiểu dữ liệu gốc trong `report/Group8_Final_Report.docx` (§4.3.2) `[CHƯA XÁC MINH — suy chiếu từ docs/01_phase1_analysis.md và report/diagrams/design/erd.py]`.
  - Nội dung các template phụ chưa mở: `customer/item_detail.html`, `customer/partials/cart_bar.html`, `customer/partials/toast.html`, `staff/kitchen_prep.html`, `staff/waiter_tasks.html`, `staff/partials/prep_card_head.html`, `staff/partials/flash.html`, `staff/partials/kpi.html` `[CHƯA XÁC MINH]`.

### 1.3. Module / Hàm / Component tái sử dụng được
- `ui/ordering/templatetags/cafe.py`: giữ nguyên 4 filter `vnd`, `status_class`, `mul`, `divmod_mmss`.
- `ui/config/nav.py`: giữ `_ITEMS`, `SHORT`, `nav_for(role, badges=None)`; chỉ sửa `staff_context()` bỏ `DEMO_USERS`.
- `ui/templates/base.html`, `customer/base_customer.html`, `staff/base_staff.html`, `staff/base_waiter.html`: tái sử dụng hoàn toàn khung layout, toast, confirm modal, CSRF header.
- **Lưu ý tương thích template:** `queue_list.html` và `waiter_list.html` đang duyệt `{% for name, qty, note in o.items %}` (tuple 3 phần tử) và đọc `o.table` (chuỗi số bàn `"07"`), `o.created` (`"HH:MM"`), `o.wait_min`, `o.item_count`, `o.total`, `o.summary`, `o.deadline_secs`, `o.deadline_left`, `o.ready_ago`. Nếu giữ nguyên hàm presenter `_serialize_order_for_staff(order)` trả về đúng dict shape này, ta tái sử dụng được gần như 100% partial staff mà không cần sửa template.

### 1.4. Mâu thuẫn phát hiện giữa Codebase `ui/` và SA (Cần chốt trước khi code)
1. **Thiếu nút chuyển sang trang Thanh toán trên `status.html` / `tracker.html`:** Hiện tại `cart_submit` redirect sang `status_order`, nhưng `status.html` và `tracker.html` **không có nút/link "Pay Now"** trỏ tới `{% url 'ordering:payment' order_id %}` khi đơn chuyển sang `Awaiting Payment`. Không bổ sung nút này thì luồng E2E từ điện thoại sẽ bị cụt sau khi Kitchen bấm Confirm.
2. **Định danh dòng giỏ hàng:** `ordering/urls.py` & `cart_body.html` đang dùng `item_id` (gây bug ghi đè khi 1 món có 2 note khác nhau), mâu thuẫn SA (UC03 dùng `cart_item_id`).
3. **Giá trị `method` trên UI vs DB:** `ordering/views.py:METHODS` và JS trong `payment.html` dùng `"cash"`, `"ewallet"`, `"card"` (chữ thường), trong khi SA/plan chốt chuẩn DB là `CASH`, `EWALLET`, `BANK_CARD`. Cần map rõ ở tầng view/service hoặc đổi đồng bộ value radio.
4. **`release_table` dùng chuỗi tên bàn thay vì `table_id`:** `staff/urls.py` đang là `history/release/<str:table>/` và `history.html` truyền `o.table`. Cần đổi sang `<int:table_id>/` (truyền `o.table_id`).
5. **Nút Log Out chỉ là link `GET /staff/login/`:** Xuất hiện ở **3 chỗ** (`base_staff.html` desktop sidebar, `base_staff.html` mobile offcanvas, `base_waiter.html` header), thiếu `POST /staff/logout/`.
6. **`cart_body.html` giới hạn `maxlength="200"`** cho ô `note`, trong khi `docs/01_phase1_analysis.md` giả định `notes <= 255`.
7. **`history.html` hardcode ngày mặc định `'2026-12-19'`** và `cashier.html` đang poll `every 15s` (không phải `5s`).
8. **`config/mock_data.py` bị lặp định nghĩa 2 lần** các hằng `CURRENT_TABLE`, `CART`, `ORDERS`, `STAFF`, `SALES_DAILY` (sẽ không dùng ở MVP nhưng cần biết khi dọn ở Phase 3).

---

## Bước 2: Plan Logic Chi Tiết Từng Task MVP

### `MVP-01` — Chốt URL/HTMX Contract trên codebase `ui/`
1. **REQ & Mục tiêu:** `REQ-01..REQ-16`. Khóa chuẩn URL, HTMX swap, enum và response error để nhánh BE (`MVP-02..09`) và FE (`MVP-10`) làm song song không xung đột.
2. **Danh sách file:**
   - `docs/04_url_htmx_contract.md` — `TẠO MỚI` — Tài liệu contract dùng chung FE/BE.
   - `ui/ordering/urls.py`, `ui/staff/urls.py` — `CHỈ CHỐT SPEC` (sửa thực tế ở `MVP-05`, `MVP-06`, `MVP-12`).
3. **Component / Contract chính:**
   - Cart URLs: `cart/update/<int:cart_item_id>/`, `cart/remove/<int:cart_item_id>/`.
   - Staff URLs: thêm `logout/` (`POST`, name `staff:logout`); đổi `history/release/<int:table_id>/`.
   - Enum mapping: `PAYMENT_METHOD_MAP = {"cash": "CASH", "ewallet": "EWALLET", "card": "BANK_CARD"}`.
   - HTMX Auth failure: nếu request có header `HX-Request: true` mà chưa login → trả `HttpResponse(status=204, headers={"HX-Redirect": reverse("staff:login")})` thay vì 302 HTML login vào vùng partial.
4. **Logic xử lý:** Không có runtime logic; rà soát đối chiếu từng partial với view trả về.
5. **Code sửa:** Chưa sửa code ở task này.
6. **DB/API/Config:** Chốt chuẩn enum `OrderStatus`, `PaymentMethod`, `PaymentStatus`, `ServiceEventStatus` dùng nhất quán cho migration `MVP-02`.
7. **Test & Verify:** Review chéo giữa Tech Lead, BE và FE trên tài liệu contract.

---

### `MVP-02` — Cấu hình MySQL 8, Models & Migrations (14 bảng)
1. **REQ & Mục tiêu:** `REQ-20`, `REQ-25`. Chuyển từ SQLite/mock sang MySQL 8.0 với đủ 14 bảng và 9 indexes theo §4.3.2 & `erd.py`.
2. **Danh sách file:**
   - `ui/requirements.txt` — `SỬA` — Thêm `mysqlclient`, `qrcode`, `Pillow`, `gunicorn`, `python-dotenv` (lý do: kết nối MySQL 8, sinh QR PNG ở `MVP-04`, chạy WSGI đa worker ở `MVP-03`, đọc `.env`).
   - `ui/config/settings.py` — `SỬA` — Cấu hình MySQL 8 từ env vars, biến `PAYMENT_WINDOW_MINUTES`, `TABLE_LOCK_TIMEOUT_MINUTES`.
   - `ui/.env.example` — `TẠO MỚI` — Mẫu biến môi trường.
   - `ui/staff/models.py` — `SỬA` — Khai báo `Role`, `StaffAccount`, `StaffSession`.
   - `ui/management/models.py` — `SỬA` — Khai báo `Category`, `MenuItem`.
   - `ui/ordering/models.py` — `SỬA` — Khai báo `Table`, `TableSession`, `Cart`, `CartItem`, `Order`, `OrderItem`, `Payment`, `ServiceEvent`, `Notification`.
   - `ui/{staff,management,ordering}/migrations/0001_initial.py` — `TẠO MỚI` — Sinh từ `makemigrations`.
3. **Class / Model signatures & trách nhiệm:**
   - `Role(id, name UNIQUE)` (`db_table="roles"`).
   - `StaffAccount(id, username UNIQUE, password_hash, full_name, role FK, is_active, created_at, updated_at)` (`db_table="staff_accounts"`), helper `set_password(raw)`, `check_password(raw)` bọc `django.contrib.auth.hashers`.
   - `StaffSession(id, staff FK, session_token UNIQUE, created_at, expires_at, is_active)` (`db_table="staff_sessions"`, index `(staff)`).
   - `Category(id, name UNIQUE, icon, is_active)` (`db_table="categories"`).
   - `MenuItem(id, category FK, name, description, price PositiveIntegerField, image_url, icon, is_available, is_active)` (`db_table="menu_items"`).
   - `Table(id, table_number UNIQUE, table_token UNIQUE, status)` (`db_table="tables"`).
   - `TableSession(id, table FK, locked_by, is_active, created_at, last_activity, ended_at, contact_name, contact_phone, contact_saved_at)` (`db_table="table_sessions"`, index `(table, is_active)`).
   - `Cart(id, table_session OneToOne, updated_at)` (`db_table="carts"`).
   - `CartItem(id, cart FK, item FK, quantity PositiveIntegerField, notes CharField(255))` (`db_table="cart_items"`, index `(cart)`).
   - `Order(id, table FK, table_session FK, request_id CharField(64) UNIQUE, status, total_amount, created_at, confirmed_at, payment_deadline, preparing_at, ready_at, served_at, rejection_reason)` (`db_table="orders"`, indexes `(status, created_at)`, `(table_session)`). **Không có `assigned_waiter_id`**.
   - `OrderItem(id, order FK, item FK PROTECT, item_name_snapshot, unit_price_snapshot, quantity, notes)` (`db_table="order_items"`, index `(order)`).
   - `Payment(id, order OneToOne UNIQUE, method, amount, status, transaction_ref, confirmed_by_staff FK nullable, paid_at, created_at, updated_at)` (`db_table="payments"`).
   - `ServiceEvent(id, order OneToOne, waiter FK nullable, status, assigned_at, served_at)` (`db_table="service_events"`, index `(waiter, status)`).
   - `Notification(id, order FK nullable, recipient_type, recipient_id, message, is_read, created_at)` (`db_table="notifications"` — tạo bảng sẵn theo ERD; `TODO Phase 2` quyết định dùng/bỏ UI).
4. **Pseudocode cấu hình `settings.py`:**
   ```text
   load_dotenv(BASE_DIR / ".env")
   DEBUG = env("DJANGO_DEBUG", "False") == "True"
   ALLOWED_HOSTS = split_csv(env("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost"))
   if env("DB_ENGINE") == "mysql":
       DATABASES["default"] = mysql_config(env DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, charset="utf8mb4", STRICT_TRANS_TABLES)
   else:
       fallback sqlite3 (chỉ dùng cho local/unit test nhanh nếu chưa bật MySQL)
   PAYMENT_WINDOW_MINUTES = int(env("PAYMENT_WINDOW_MINUTES", "10"))
   TABLE_LOCK_TIMEOUT_MINUTES = int(env("TABLE_LOCK_TIMEOUT_MINUTES", "120"))
   STAFF_SESSION_HOURS = int(env("STAFF_SESSION_HOURS", "12"))
   ```
5. **Code sửa:** `settings.py` hiện hardcode `DEBUG = True`, `ALLOWED_HOSTS = []`, `sqlite3` → chuyển sang env-driven; không phá vỡ app nào vì chưa có view nào đọc DB.
6. **DB / Migration / Rollback:**
   - Migrate: `python manage.py migrate`.
   - Rollback: `python manage.py migrate ordering zero && python manage.py migrate management zero && python manage.py migrate staff zero`.
   - Env vars mới: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `PAYMENT_WINDOW_MINUTES`, `TABLE_LOCK_TIMEOUT_MINUTES`, `STAFF_SESSION_HOURS`.
7. **Test & Verify:** Chạy `migrate` → kiểm tra `SHOW TABLES;` (đủ 14 bảng nghiệp vụ) → kiểm tra `SHOW INDEX FROM orders/payments/service_events/staff_sessions/table_sessions/cart_items/order_items;` (đủ 9 indexes) → test rollback về `zero` và `migrate` lại.

---

### `MVP-03` — Setup Staging, CI, Structured Logging & Rollback
1. **REQ & Mục tiêu:** `REQ-21`, `REQ-24`, `REQ-27`. Hạ tầng staging HTTPS, logging có cấu trúc không lộ secret, CI kiểm tra tự động và quy trình rollback.
2. **Danh sách file:**
   - `ui/config/settings.py` — `SỬA` — Thêm `LOGGING` (RotatingFileHandler + console formatter có timestamp, level, module, message), `STATIC_ROOT = BASE_DIR / "staticfiles"`.
   - `ui/config/urls.py` — `SỬA` — Thêm `path("healthz/", ...)` trả `200 OK` (kiểm tra kết nối DB `SELECT 1`) phục vụ script deploy.
   - `.github/workflows/ci.yml` — `TẠO MỚI` — Chạy `manage.py check`, `makemigrations --check --dry-run`, `manage.py test`.
   - `deploy/nginx_qrcafe.conf`, `deploy/gunicorn.service`, `deploy/deploy.sh`, `deploy/rollback.sh` — `TẠO MỚI` — Cấu hình VPS và quy trình deploy/rollback.
3. **Component:**
   - `healthz(request) -> JsonResponse({"status": "ok"})` (hoặc 503 nếu DB lỗi).
   - `SensitiveDataFilter(logging.Filter)`: che trường `password`, `session_token`, `device_token` nếu xuất hiện trong log record.
4. **Pseudocode `deploy.sh` & `rollback.sh`:**
   ```text
   deploy.sh <git_tag>:
     mysqldump -> backups/db_<timestamp>.sql.gz
     git fetch && git checkout <git_tag>
     pip install -r ui/requirements.txt
     python ui/manage.py migrate --noinput
     python ui/manage.py collectstatic --noinput
     sudo systemctl restart gunicorn
     curl -f https://<staging>/healthz/ || trigger rollback.sh <prev_tag>
   ```
5. **Code sửa:** `config/urls.py` chỉ thêm route `healthz/`, không ảnh hưởng 3 app hiện có.
6. **Config/Env:** `LOG_DIR`, `DJANGO_SECURE_SSL_REDIRECT` (True trên staging).
7. **Test & Verify:** Đẩy commit test CI pass; chạy 1 vòng `deploy.sh` → gọi `https://<staging>/healthz/` → chạy `rollback.sh` về tag trước đó → kiểm tra file log không chứa plaintext password.

---

### `MVP-04` — Seed dữ liệu khởi tạo (`seed_demo`) & sinh QR token
1. **REQ & Mục tiêu:** `REQ-01`, `REQ-02`, `REQ-15`. Thay thế `config/mock_data.py` bằng dữ liệu thật trong MySQL và sinh ảnh QR cho các bàn.
2. **Danh sách file:**
   - `ui/ordering/management/__init__.py`, `ui/ordering/management/commands/__init__.py`, `ui/ordering/management/commands/seed_demo.py` — `TẠO MỚI` — Django management command.
3. **Class & signature:**
   - `Command(BaseCommand)`: `add_arguments(--base-url, --qr-dir, --password)`, `handle(*args, **options)`.
4. **Pseudocode `handle()`:**
   ```text
   with transaction.atomic():
     1. get_or_create 4 Roles: Kitchen, Cashier, Waiter, Manager
     2. update_or_create 4 StaffAccounts (manager.hoa, cashier.minh, kitchen.tuan, waiter.lan)
        hash mật khẩu bằng set_password(options["password"])
     3. get_or_create 10 Tables ("01".."10"):
        nếu tạo mới -> gán table_token = secrets.token_urlsafe(12), status = "Available"
        nếu truyền --qr-dir -> dùng qrcode.make(f"{base_url}/t/{t.table_token}/").save(...)
     4. get_or_create 3 Categories (Coffee, Tea, Pastries) is_active=True
     5. get_or_create 10 MenuItems (9 món is_available=True, 1 món Cappuccino is_available=False)
   in ra bảng tóm tắt tài khoản & đường dẫn QR
   ```
5. **Code sửa:** Không sửa file cũ.
6. **DB/Config:** Không đổi schema; yêu cầu `MVP-02` đã migrate.
7. **Test & Verify:** Chạy `python manage.py seed_demo --base-url http://127.0.0.1:8000 --qr-dir /tmp/qr` 2 lần liên tiếp → đếm số bản ghi không tăng gấp đôi; mở 1 ảnh PNG quét ra đúng URL `/t/<token>/`.

---

### `MVP-05` — Thay Auth giả bằng `staff_sessions` & RBAC thật
1. **REQ & Mục tiêu:** `REQ-15`, `REQ-23`, `REQ-24`. Đóng lỗ hổng mở toang `/staff/*` và `/staff/manage/*`, triển khai đăng nhập/đăng xuất bằng `staff_sessions` và phân quyền 4 vai trò (Manager kế thừa Cashier).
2. **Danh sách file:**
   - `ui/staff/auth.py` — `TẠO MỚI` — `get_current_staff(request)`, `create_staff_session(staff)`, `invalidate_staff_session(token)`, decorator `@staff_required(*allowed_roles)`.
   - `ui/staff/urls.py` — `SỬA` — Thêm `path("logout/", views.logout, name="logout")`.
   - `ui/staff/views.py` — `SỬA` — Sửa `login()`, thêm `logout()`, gắn `@staff_required(...)` cho toàn bộ view Kitchen/Cashier/History/Waiter, đổi lời gọi `staff_context(request, ...)`.
   - `ui/management/views.py` — `SỬA` — Gắn `@staff_required("Manager")` cho toàn bộ view (chưa đổi logic mock CRUD ở MVP — `TODO Phase 2: BL-05/BL-06/BL-09`).
   - `ui/config/nav.py` — `SỬA` — Sửa `staff_context(request, active_nav, **extra)` đọc `request.staff_user` thay vì `DEMO_USERS[role]`.
   - `ui/templates/staff/base_staff.html`, `ui/templates/staff/base_waiter.html` — `SỬA` — Đổi 3 nút Log Out sang `<form method="post" action="{% url 'staff:logout' %}">{% csrf_token %}...`.
3. **Signatures:**
   - `get_current_staff(request) -> StaffAccount | None`
   - `staff_required(*allowed_roles: str) -> Callable`
   - `login(request) -> HttpResponse`
   - `logout(request) -> HttpResponse` (`@require_POST`)
   - `staff_context(request, active_nav: str, **extra) -> dict`
4. **Pseudocode `staff_required` & `login` / `logout`:**
   ```text
   get_current_staff(request):
     token = request.COOKIES.get("staff_session_token")
     if not token: return None
     sess = StaffSession.objects.select_related("staff__role")
            .filter(session_token=token, is_active=True, expires_at__gt=now(), staff__is_active=True).first()
     return sess.staff if sess else None

   @staff_required(*allowed_roles):
     staff = get_current_staff(request)
     if staff is None:
       if request.headers.get("HX-Request"):
         return HttpResponse(status=204, headers={"HX-Redirect": reverse("staff:login")})
       return redirect("staff:login")
     if allowed_roles and staff.role.name not in allowed_roles:
       return HttpResponse("Forbidden", status=403)
     request.staff_user = staff
     return view_func(request, *args, **kwargs)

   login(request):
     if POST:
       acct = StaffAccount.objects.select_related("role").filter(username=username, is_active=True).first()
       if acct and acct.check_password(password):
         token = secrets.token_urlsafe(32)
         StaffSession.objects.create(staff=acct, session_token=token, expires_at=now() + STAFF_SESSION_HOURS)
         resp = redirect(_ROLE_HOME[acct.role.name])
         resp.set_cookie("staff_session_token", token, httponly=True, samesite="Lax", secure=not DEBUG)
         return resp
       error = True (ghi log warning với username, KHÔNG log password)
     render login.html

   logout(request):
     token = request.COOKIES.get("staff_session_token")
     if token:
       StaffSession.objects.filter(session_token=token).update(is_active=False)
       # TODO Phase 2 (BL-04): nếu là Waiter thì trả task Assigned về Unassigned & reassign
     resp = redirect("staff:login")
     resp.delete_cookie("staff_session_token")
     return resp
   ```
5. **Code sửa & ảnh hưởng:**
   - `staff_context(role, active_nav, **extra)` đang được gọi ở `staff/views.py` (6 chỗ) và `management/views.py` (1 chỗ trong `_ctx`). Đổi signature sang `staff_context(request, active_nav, **extra)` và cập nhật đồng loạt tất cả caller.
   - `staff/views.py:history()` hiện đọc `?as=manager` → bỏ, dùng thẳng `request.staff_user.role.name`.
   - `staff/views.py:history_detail()` hiện hardcode `"Cashier"` → dùng `request.staff_user`.
6. **API/Config:** Thêm `POST /staff/logout/`; cookie `staff_session_token`.
7. **Test & Verify:** Truy cập ẩn danh `/staff/kitchen/queue/`, `/staff/cashier/`, `/staff/manage/menu/` → 302 về `/staff/login/`; đăng nhập Kitchen vào `/staff/cashier/` → 403; đăng nhập Manager vào `/staff/cashier/` và `/staff/history/` → 200; bấm Log Out → cookie bị xóa và `StaffSession.is_active == False`.

---

### `MVP-06` — Lát cắt 1: Thay `_CART` mock bằng DB thật (`scan` → `menu` → `cart`)
1. **REQ & Mục tiêu:** `REQ-01`, `REQ-02`, `REQ-03`. Toàn bộ luồng quét QR, xem thực đơn, quản lý giỏ hàng chạy trên MySQL; sửa bug `item_id` → `cart_item_id`.
2. **Danh sách file:**
   - `ui/ordering/services.py` — `TẠO MỚI` — Các hàm dịch vụ phiên bàn, menu, giỏ hàng.
   - `ui/ordering/urls.py` — `SỬA` — Đổi `cart/update/<int:cart_item_id>/` và `cart/remove/<int:cart_item_id>/`.
   - `ui/ordering/views.py` — `SỬA` — Bỏ `_CART`, `_LAST_REMOVED`, `_items()`, `_visible_items()`; gọi `ordering/services.py`.
3. **Signatures (`ui/ordering/services.py`):**
   - `get_active_table_session(request) -> TableSession | None`
   - `start_or_resume_session_basic(request, table_token: str) -> tuple[TableSession, str]` *(bản cơ bản cho M1; `MVP-12` nâng cấp `SELECT FOR UPDATE` + lock)*
   - `get_menu_groups(cat_id: int | None, q: str) -> tuple[list[Category], list[dict]]`
   - `get_cart_summary(session: TableSession) -> dict` (trả `cart_items`, `cart_lines`, `cart_count`, `cart_total`)
   - `add_to_cart(session: TableSession, item_id: int, qty: int, note: str) -> tuple[bool, str]`
   - `update_cart_item(session: TableSession, cart_item_id: int, delta: int | None, note: str | None) -> None`
   - `remove_cart_item(session: TableSession, cart_item_id: int) -> str | None`
4. **Pseudocode trọng tâm:**
   ```text
   scan(request, table_token):
     table = get_object_or_404(Table, table_token=table_token, status="Available")
     session = tạo/lấy TableSession active cho table
     resp = redirect("ordering:menu")   # TODO Phase 2 (BL-07): bật lại redirect ordering:contact
     resp.set_cookie("table_session", str(session.id), httponly=True, samesite="Lax", secure=not DEBUG)
     return resp

   add_to_cart(session, item_id, qty, note):
     validate 1 <= qty <= 20; note = note.strip()[:255]
     item = MenuItem.objects.select_related("category").filter(id=item_id, is_active=True, category__is_active=True).first()
     if not item or not item.is_available: return (False, "Item is sold out or unavailable")
     with transaction.atomic():
       cart, _ = Cart.objects.get_or_create(table_session=session)
       line = CartItem.objects.filter(cart=cart, item=item, notes=note).first()
       if line:
         line.quantity = min(20, line.quantity + qty); line.save(update_fields=["quantity"])
       else:
         CartItem.objects.create(cart=cart, item=item, quantity=qty, notes=note)
     return (True, f"Added {qty} × {item.name}")

   update_cart_item(session, cart_item_id, delta, note):
     line = CartItem.objects.filter(id=cart_item_id, cart__table_session=session).first()
     if not line: return
     if delta is not None: line.quantity = max(1, min(20, line.quantity + delta))
     if note is not None: line.notes = note.strip()[:255]
     line.save()
   ```
5. **Code sửa & ảnh hưởng:**
   - `cart_update` / `cart_remove` đổi tham số từ `item_id` sang `cart_item_id` → **ảnh hưởng trực tiếp** `templates/customer/partials/cart_body.html` (phối hợp gộp cùng PR-05).
   - `cart_restore` (Undo toast): tạm trả `_cart_fragment` không làm gì trong MVP (`TODO Phase 3: BL-12` quyết định bỏ/giữ).
6. **API/Config:** Đổi URL `cart/update/<int:cart_item_id>/`, `cart/remove/<int:cart_item_id>/`.
7. **Test & Verify:** Quét QR bàn 01 → thêm 1 `Salted Cream Coffee` (note "Ít đá") và 1 `Salted Cream Coffee` (note "Ít đường") → kiểm tra bảng `cart_items` có 2 dòng riêng → tăng số lượng dòng 1 không ảnh hưởng dòng 2 → thử thêm món `Sold Out` bị chặn.

---

### `MVP-07` — Lát cắt 2: Thay `cart_submit` & Kitchen Queue mock bằng DB Transaction
1. **REQ & Mục tiêu:** `REQ-04`, `REQ-08`, `REQ-25`. Gửi đơn nguyên tử có idempotency (`request_id`) và duyệt đơn FIFO tại Kitchen trên MySQL.
2. **Danh sách file:**
   - `ui/ordering/services.py` — `SỬA` — Thêm `submit_order(session, request_id)`.
   - `ui/ordering/views.py` — `SỬA` — Sửa `cart_submit()` và truyền `request_id = str(uuid.uuid4())` vào context `cart()` / `_cart_fragment()`.
   - `ui/staff/services.py` — `TẠO MỚI` — `_serialize_order_for_staff(order)`, `get_pending_orders()`, `confirm_order(order_id)`, `get_staff_badges(staff_user)`.
   - `ui/staff/views.py` — `SỬA` — Chuyển `kitchen_queue`, `kitchen_queue_partial`, `kitchen_confirm`, `_badges` sang đọc/ghi DB (`kitchen_reject`: `TODO Phase 2: BL-02`).
3. **Signatures:**
   - `submit_order(session: TableSession, request_id: str) -> tuple[Order | None, str | None]`
   - `confirm_order(order_id: int) -> tuple[bool, str]`
4. **Pseudocode transaction:**
   ```text
   submit_order(session, request_id):
     if not request_id: return (None, "Invalid request")
     existing = Order.objects.filter(request_id=request_id, table_session=session).first()
     if existing: return (existing, None)   # Idempotent hit
     with transaction.atomic():
       cart = Cart.objects.select_for_update().filter(table_session=session).first()
       lines = list(CartItem.objects.select_related("item__category").filter(cart=cart))
       if not lines: return (None, "Your cart is empty")
       for l in lines:
         if not (l.item.is_active and l.item.is_available and l.item.category.is_active):
           return (None, f"{l.item.name} is no longer available. Please remove it from cart.")
       total = sum(l.item.price * l.quantity for l in lines)
       order = Order.objects.create(
           table=session.table, table_session=session, request_id=request_id,
           status="Pending", total_amount=total)
       OrderItem.objects.bulk_create([
           OrderItem(order=order, item=l.item, item_name_snapshot=l.item.name,
                     unit_price_snapshot=l.item.price, quantity=l.quantity, notes=l.notes)
           for l in lines])
       CartItem.objects.filter(cart=cart).delete()
     return (order, None)

   confirm_order(order_id):
     deadline = now() + timedelta(minutes=settings.PAYMENT_WINDOW_MINUTES)
     updated = Order.objects.filter(id=order_id, status="Pending").update(
         status="Awaiting Payment", confirmed_at=now(), payment_deadline=deadline)
     if updated == 0:
       return (False, f"Order #{order_id} was already processed.")
     return (True, f"Order #{order_id} confirmed — customer can now pay.")
   ```
5. **Code sửa & ảnh hưởng:** `cart_submit()` cũ luôn redirect tới `ORDER_ID = 1052` → nay redirect tới `order.id` thật; nếu lỗi hết hàng → render lại `cart.html` kèm `error_msg`. `kitchen_queue` cũ đọc dict `ORDERS` → nay đọc MySQL.
6. **DB/Config:** Bắt `IntegrityError` trên `UNIQUE orders.request_id` (trường hợp 2 request đồng thời cùng mili-giây) rồi query lại `Order` theo `request_id` để trả về idempotent.
7. **Test & Verify:** Bấm Submit đơn → kiểm tra DB có 1 `Order` (`Pending`), `OrderItem` snapshot đúng giá, `CartItem` rỗng; gửi lại POST với cùng `request_id` → vẫn chỉ 1 đơn; đăng nhập Kitchen thấy đơn trên Queue → bấm Confirm → đơn biến mất khỏi Queue, `status="Awaiting Payment"`, `payment_deadline = confirmed_at + 10m`.

---

### `MVP-08` — Lát cắt 3: `PaymentGatewayAdapter` Stub & Cashier Confirm Cash thật
1. **REQ & Mục tiêu:** `REQ-05`, `REQ-12`, `REQ-25`. Khách thanh toán non-cash mô phỏng hoặc chọn tiền mặt; Cashier xác nhận thu tiền mặt nguyên tử; lazy-check quá hạn `payment_deadline`.
2. **Danh sách file:**
   - `ui/ordering/payment_gateway.py` — `TẠO MỚI` — ABC `PaymentGatewayAdapter` và `SimulatedPaymentGatewayStub`.
   - `ui/ordering/services.py` — `SỬA` — Thêm `lazy_expire_if_needed(order)`, `process_customer_payment(session, order_id, raw_method)`.
   - `ui/ordering/views.py` — `SỬA` — Chuyển `payment(request, order_id)` sang DB thật.
   - `ui/staff/services.py` — `SỬA` — Thêm `get_cashier_context(q)`, `confirm_cash_payment(order_id, staff_user)`.
   - `ui/staff/views.py` — `SỬA` — Chuyển `cashier`, `cashier_partial`, `cashier_confirm` sang DB thật (bỏ `STATE["cash_confirmed"]`, `STATE["cash_collected"]`).
3. **Signatures:**
   - `PaymentGatewayAdapter.charge(order_id: int, amount: int, method: str) -> PaymentResult(success: bool, ref: str, error: str | None)`
   - `lazy_expire_if_needed(order: Order) -> bool`
   - `process_customer_payment(session: TableSession, order_id: int, raw_method: str) -> tuple[str, Order]`
   - `confirm_cash_payment(order_id: int, staff: StaffAccount) -> tuple[bool, str]`
4. **Pseudocode:**
   ```text
   lazy_expire_if_needed(order):   # TODO Phase 2 (BL-01): bổ sung APScheduler quét nền
     if order.status == "Awaiting Payment" and order.payment_deadline and now() >= order.payment_deadline:
       with transaction.atomic():
         n = Order.objects.filter(id=order.id, status="Awaiting Payment", payment_deadline__lte=now()).update(status="Cancelled")
         if n:
           Payment.objects.filter(order_id=order.id, status="Pending").update(status="Cancelled")
           return True
     return order.status == "Cancelled"

   process_customer_payment(session, order_id, raw_method):
     method = PAYMENT_METHOD_MAP.get(raw_method)  # cash->CASH, ewallet->EWALLET, card->BANK_CARD
     if not method: raise ValueError("Invalid payment method")
     with transaction.atomic():
       order = Order.objects.select_for_update().get(id=order_id, table_session=session)
       if order.status == "Paid": return ("ALREADY_PAID", order)
       if order.status != "Awaiting Payment": return ("INVALID_STATE", order)
       if now() >= order.payment_deadline:
         order.status = "Cancelled"; order.save(update_fields=["status"])
         Payment.objects.filter(order=order, status="Pending").update(status="Cancelled")
         return ("EXPIRED", order)
       if method == "CASH":
         Payment.objects.update_or_create(
             order=order, defaults={"method": "CASH", "amount": order.total_amount, "status": "Pending"})
         return ("CASH_PENDING", order)
       res = SimulatedPaymentGatewayStub().charge(order.id, order.total_amount, method)
       if res.success:
         Payment.objects.update_or_create(
             order=order, defaults={"method": method, "amount": order.total_amount,
                                    "status": "Success", "transaction_ref": res.ref, "paid_at": now()})
         order.status = "Paid"; order.save(update_fields=["status"])
         return ("PAID", order)
       return ("FAILED", order)

   confirm_cash_payment(order_id, staff):
     with transaction.atomic():
       order = Order.objects.select_for_update().select_related("payment").filter(id=order_id).first()
       if not order: return (False, "Order not found.")
       if order.status == "Paid": return (True, f"Order #{order_id} was already confirmed.")   # Idempotent
       if order.status != "Awaiting Payment": return (False, f"Order #{order_id} is {order.status}.")
       if now() >= order.payment_deadline:
         order.status = "Cancelled"; order.save(update_fields=["status"])
         Payment.objects.filter(order=order, status="Pending").update(status="Cancelled")
         return (False, f"Order #{order_id} expired and was cancelled.")
       if not hasattr(order, "payment") or order.payment.method != "CASH":
         return (False, "Order is not awaiting cash payment.")
       order.payment.status = "Success"
       order.payment.confirmed_by_staff = staff
       order.payment.paid_at = now()
       order.payment.save(update_fields=["status", "confirmed_by_staff", "paid_at", "updated_at"])
       order.status = "Paid"; order.save(update_fields=["status"])
     return (True, f"Cash payment for order #{order_id} confirmed — sent to the kitchen.")
   ```
5. **Code sửa & ảnh hưởng:** `payment()` cũ không lưu gì và luôn hiển thị `ORDER_ID = 1052`; `cashier_confirm()` cũ cập nhật dict `ORDERS` + `STATE`. KPI `kpi_confirmed` và `kpi_collected` nay tính bằng `Payment.objects.filter(method="CASH", status="Success", paid_at__date=localdate())`.
6. **DB/Config:** Tận dụng `OneToOneField` (`UNIQUE payments.order_id`) đảm bảo đổi phương thức (`CASH` ↔ `EWALLET`) chỉ cập nhật đúng 1 bản ghi `Payment`.
7. **Test & Verify:** Đơn 1 chọn `E-wallet` → nhảy `Paid` ngay; Đơn 2 chọn `Cash` → hiện trên màn hình Cashier kèm đếm ngược → Cashier bấm Confirm Cash Received → chuyển `Paid`, lưu `confirmed_by_staff_id`; chỉnh `payment_deadline` về quá khứ → bấm thanh toán/confirm đều trả `Cancelled`.

---

### `MVP-09` — Lát cắt 4: Kitchen Prep → Gán Waiter (`service_events`) → Served → Tracking
1. **REQ & Mục tiêu:** `REQ-07`, `REQ-09`, `REQ-11`, `REQ-25`. Khép kín vòng đời `Paid → Preparing → Ready → Served` trên DB thật, tự phân công Waiter on-duty ít task nhất, cập nhật tracking khách.
2. **Danh sách file:**
   - `ui/staff/services.py` — `SỬA` — Thêm `get_prep_board()`, `advance_preparation(order_id)`, `assign_waiter_if_unassigned(order_id)`, `get_waiter_tasks(waiter)`, `confirm_served(order_id, waiter)`.
   - `ui/staff/views.py` — `SỬA` — Chuyển `kitchen_prep*`, `waiter_tasks*`, `waiter_serve` sang DB thật (bỏ hardcode `"Lan"`, bỏ `READY_AGO`, `STATE["served_today"]`).
   - `ui/ordering/views.py` — `SỬA` — Chuyển `status()`, `status_tracker()`, `_status_ctx()` sang đọc DB thật (trả `order`, `steps`, `lines`, `payment_method`, `can_pay`, `is_terminal`).
3. **Signatures:**
   - `advance_preparation(order_id: int) -> tuple[bool, str | None]`
   - `assign_waiter_if_unassigned(order_id: int) -> StaffAccount | None`
   - `confirm_served(order_id: int, waiter: StaffAccount) -> tuple[bool, str]`
4. **Pseudocode:**
   ```text
   advance_preparation(order_id):
     if Order.objects.filter(id=order_id, status="Paid").update(status="Preparing", preparing_at=now()):
       return (True, None)
     with transaction.atomic():
       if not Order.objects.filter(id=order_id, status="Preparing").update(status="Ready", ready_at=now()):
         return (False, "Order state already changed.")
       ServiceEvent.objects.get_or_create(order_id=order_id, defaults={"status": "Unassigned"})
     waiter = assign_waiter_if_unassigned(order_id)
     msg = f"Order #{order_id} is ready — assigned to waiter {waiter.full_name}." if waiter \
           else f"Order #{order_id} is ready — waiting for an on-duty waiter."
     return (True, msg)

   assign_waiter_if_unassigned(order_id):
     candidates = StaffAccount.objects.filter(
         role__name="Waiter", is_active=True,
         staffsession__is_active=True, staffsession__expires_at__gt=now()
     ).distinct().annotate(
         open_tasks=Count("serviceevent", filter=Q(serviceevent__status="Assigned"))
     ).order_by("open_tasks", "id")
     chosen = candidates.first()
     if not chosen: return None
     updated = ServiceEvent.objects.filter(order_id=order_id, waiter__isnull=True, status="Unassigned").update(
         waiter=chosen, status="Assigned", assigned_at=now())
     return chosen if updated else None

   confirm_served(order_id, waiter):
     with transaction.atomic():
       ev = ServiceEvent.objects.select_for_update().select_related("order").filter(order_id=order_id).first()
       if not ev or ev.waiter_id != waiter.id:
         return (False, "You are not assigned to this order.")
       if ev.status == "Served": return (True, "Already marked as served.")
       if ev.order.status != "Ready": return (False, "Order is not Ready.")
       ts = now()
       ev.status = "Served"; ev.served_at = ts; ev.save(update_fields=["status", "served_at"])
       ev.order.status = "Served"; ev.order.served_at = ts; ev.order.save(update_fields=["status", "served_at"])
     return (True, f"Order #{order_id} (Table {ev.order.table.table_number}) marked as served.")
   ```
5. **Code sửa & ảnh hưởng:** `waiter_tasks` cũ hardcode `waiter="Lan"` và user `"Vo Ngoc Lan"` → nay dùng `request.staff_user`. `ordering/views.py:status(request, order_id=None)` khi không truyền `order_id` sẽ lấy đơn mới nhất của `session` (nếu chưa có đơn nào → `empty=True`).
6. **DB/Config:** Sử dụng index `service_events(waiter_id, status)` cho `Count` và query task Waiter.
7. **Test & Verify:** Đăng nhập Waiter ở trình duyệt 2 → Kitchen bấm Start Preparing → Mark Ready → thấy đơn tự nhảy sang màn hình Waiter → Waiter bấm Confirm Served → màn hình tracking của khách chuyển sang `Served`.

---

### `MVP-10` — Patch Template `ui/` khớp dữ liệu thật & Polling
1. **REQ & Mục tiêu:** `REQ-04..REQ-08`, `REQ-19`, `REQ-22`. Chỉnh tối thiểu các template sẵn có để nối sạch với BE thật, dừng poll khi đơn kết thúc và mở nút thanh toán trên tracker.
2. **Danh sách file:**
   - `ui/templates/customer/partials/submit_bar.html` — `SỬA` — Thêm `<input type="hidden" name="request_id" value="{{ request_id }}">`.
   - `ui/templates/customer/partials/cart_body.html` — `SỬA` — Đổi `l.item_id` → `l.id` ở `cart_remove`, `cart_update`, `id="note-{{ l.id }}"`; hiển thị `error_msg` nếu có món hết hàng lúc submit; nâng `maxlength="255"`.
   - `ui/templates/customer/partials/tracker.html` — `SỬA` — (a) Chỉ gắn `hx-trigger="every 5s"` khi `not is_terminal`; (b) bỏ `?demo=rejected`; (c) thêm khối hiển thị `Cancelled`; (d) **thêm nút "Pay Now" (`{% url 'ordering:payment' order_id %}`) khi `order.status == "Awaiting Payment"`** (và hiển thị hướng dẫn thanh toán tiền mặt nếu đã chọn `CASH`).
   - `ui/templates/customer/status.html` — `SỬA` — Điều chỉnh dòng `Paid by ...` chỉ hiện khi đã có `payment_method` (không hardcode khi `Pending`/`Cancelled`).
   - `ui/templates/staff/history.html` — `SỬA` — Đổi `{% url 'staff:release_table' o.table %}` → `{% url 'staff:release_table' o.table_id %}`; bỏ default cứng `'2026-12-19'` thay bằng `today_iso`.
   - `ui/templates/staff/kitchen_queue.html`, `cashier.html` — `SỬA` — Bỏ `{{ demo_qs }}`.
3. **Component / Context mới cần khớp:**
   - `submit_bar.html`: cần `request_id`.
   - `tracker.html`: cần `is_terminal` (`bool`), `cancelled` (`bool`), `rejected` (`bool`), `can_pay` (`bool`), `cash_pending` (`bool`).
4. **Logic template (pseudocode):**
   ```html
   <div id="tracker" {% if not is_terminal %}hx-get="{% url 'ordering:status_tracker' order_id %}" hx-trigger="every 5s" hx-swap="outerHTML"{% endif %}>
     {% if rejected %} ... {% elif cancelled %} ... alert Cancelled ... {% else %}
       {% if can_pay %}
         <a href="{% url 'ordering:payment' order_id %}" class="btn btn-primary ...">
           {% if cash_pending %}Change Payment Method / View Counter Info{% else %}Pay Now ({{ order.total|vnd }}){% endif %}
         </a>
       {% endif %}
       <ol class="tracker">...</ol>
       {% if not is_terminal %}<div>Live — updates every 5 seconds</div>{% endif %}
     {% endif %}
   </div>
   ```
5. **Code sửa & ảnh hưởng:** Cần phối hợp đồng bộ `l.id` (`cart_body.html`) với `MVP-06` và `o.table_id` (`history.html`) với `MVP-12`.
6. **API/Config:** Không thay đổi DB.
7. **Test & Verify:** Mở DevTools Network trên `status.html`: khi `Pending`/`Preparing` thấy request `status/tracker/` mỗi 5s; khi chuyển `Served`/`Cancelled` → request polling dừng hẳn; khi `Awaiting Payment` thấy nút `Pay Now` bấm sang đúng `payment.html`.

---

### `MVP-11` — Deploy Walking Skeleton lên Staging & Smoke Test E2E **(Milestone M1)**
1. **REQ & Mục tiêu:** `REQ-01..REQ-12`. Xác nhận luồng chính chạy thông E2E trên môi trường thật (staging HTTPS + MySQL 8 + Gunicorn).
2. **Danh sách file:** Không sửa code nghiệp vụ; tạo checklist nghiệm thu `docs/m1_smoke_test.md` (nếu cần).
3. **Kịch bản verify thủ công:**
   - Deploy lên staging bằng `deploy.sh`, chạy `seed_demo`.
   - Chạy 2 luồng song song trên điện thoại thật + laptop: (1) QR → Menu → Cart (2 dòng cùng món khác note) → Submit → Kitchen Confirm → Pay E-wallet → Prep → Ready → Waiter Served → Tracker dừng poll; (2) QR → Submit → Kitchen Confirm → Pay Cash → Cashier Confirm Cash → Prep → Ready → Waiter Served.
   - Kiểm tra log Gunicorn/Nginx và bảng MySQL.

---

### `MVP-12` — Chống Race Lock bàn (`SELECT FOR UPDATE`) & `release_table` thật
1. **REQ & Mục tiêu:** `REQ-01`, `REQ-13`, `REQ-25`. Ngăn 2 điện thoại cùng chiếm 1 bàn; cho phép Cashier/Manager mở khóa bàn thủ công trong DB (timeout 2h là safety net).
2. **Danh sách file:**
   - `ui/ordering/services.py` — `SỬA` — Nâng cấp `acquire_table_lock(request, table_token)` dùng `select_for_update()`.
   - `ui/ordering/views.py` — `SỬA` — `scan()` dùng `acquire_table_lock()`, `table_in_use()` nhận `table_number` từ query/session thay vì `md.CURRENT_TABLE`.
   - `ui/staff/urls.py` — `SỬA` — Đổi `history/release/<int:table_id>/`.
   - `ui/staff/services.py` — `SỬA` — Thêm `release_table_lock(table_id)` và phiên bản tối thiểu đọc bảng `orders` hôm nay + trạng thái `table_locked` từ `table_sessions` cho màn hình `history` (lọc nâng cao toàn bộ lịch sử: `TODO Phase 2: BL-08`).
   - `ui/staff/views.py` — `SỬA` — Chuyển `release_table(request, table_id)` sang DB thật; cập nhật `history()` tối thiểu đọc từ DB để nút Release table hoạt động thật.
3. **Signatures:**
   - `acquire_table_lock(device_token: str | None, table_token: str) -> tuple[str, Table, TableSession | None, str]` (status: `"ACQUIRED" | "RESUMED" | "LOCKED_BY_OTHER"`)
   - `release_table_lock(table_id: int) -> int`
4. **Pseudocode:**
   ```text
   acquire_table_lock(device_token, table_token):
     with transaction.atomic():
       table = Table.objects.select_for_update().get(table_token=table_token, status="Available")
       cutoff = now() - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)
       # Lazy release các phiên quá hạn 2 giờ (TODO Phase 2 BL-01: APScheduler dọn nền)
       TableSession.objects.filter(table=table, is_active=True, last_activity__lt=cutoff).update(
           is_active=False, locked_by=None, ended_at=now())
       active = TableSession.objects.filter(table=table, is_active=True).first()
       if active:
         if device_token and active.locked_by == device_token:
           active.last_activity = now(); active.save(update_fields=["last_activity"])
           return ("RESUMED", table, active, device_token)
         return ("LOCKED_BY_OTHER", table, None, "")
       new_token = device_token or secrets.token_urlsafe(32)
       sess = TableSession.objects.create(table=table, locked_by=new_token, is_active=True, last_activity=now())
       return ("ACQUIRED", table, sess, new_token)

   release_table_lock(table_id):
     return TableSession.objects.filter(table_id=table_id, is_active=True).update(
         is_active=False, locked_by=None, ended_at=now())
   ```
5. **Code sửa & ảnh hưởng:** `scan()` set thêm cookie `device_token` (`HttpOnly`, `SameSite=Lax`, `max_age=7200`). `release_table()` cũ sửa dict `LOCKED_TABLES` → nay update `table_sessions`.
6. **API/Config:** URL đổi sang `POST /staff/history/release/<int:table_id>/`.
7. **Test & Verify:** Điện thoại 1 (hoặc Chrome thường) quét QR bàn 01 → vào menu; Điện thoại 2 (hoặc tab ẩn danh) quét cùng QR → thấy *"Table 01 Is In Use"*; Cashier vào `Orders & Transactions` bấm `Release table` → Điện thoại 2 quét lại vào được menu.

---

### `MVP-13` — Hardening RBAC, chống IDOR phiên bàn & Validate đầu vào
1. **REQ & Mục tiêu:** `REQ-23`, `REQ-24`. Đảm bảo cô lập tuyệt đối phiên bàn khách hàng, validate toàn bộ đầu vào và gỡ sạch phụ thuộc `mock_data` trên luồng MVP.
2. **Danh sách file:**
   - `ui/ordering/views.py` — `SỬA` — Tạo helper/decorator `@require_table_session` kiểm tra cookie `table_session` + `device_token` khớp `TableSession(is_active=True, locked_by=device_token)`; áp cho mọi endpoint `menu`, `item_detail`, `cart*`, `payment`, `status*`; bỏ hoàn toàn `from config import mock_data as md`.
   - `ui/staff/views.py` — `SỬA` — Gỡ `from config import mock_data as md` khỏi các luồng MVP (`login`, `kitchen_queue*`, `kitchen_prep*`, `cashier*`, `waiter*`, `release_table`). *(Giữ `TODO Phase 2` cho `availability*` và `history_detail` nếu chưa chuyển hết ở MVP).*
   - `ui/config/settings.py` — `SỬA` — Rà soát `SESSION_COOKIE_HTTPONLY = True`, `CSRF_COOKIE_SAMESITE = "Lax"`, `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` khi chạy sau Nginx.
3. **Pseudocode `@require_table_session`:**
   ```text
   sid = request.COOKIES.get("table_session")
   dtok = request.COOKIES.get("device_token")
   sess = TableSession.objects.select_related("table").filter(id=sid, is_active=True, locked_by=dtok).first()
   if not sess:
     return render("customer/session_expired.html" hoặc trả 403 yêu cầu quét lại QR)
   sess.last_activity = now(); sess.save(update_fields=["last_activity"])
   request.table_session = sess
   ```
   - Với mọi endpoint nhận `order_id`: bắt buộc `get_object_or_404(Order, id=order_id, table_session=request.table_session)`.
4. **Code sửa & ảnh hưởng:** Mọi request `ordering` không có cookie hợp lệ (hoặc sau khi Cashier đã `Release table`) sẽ bị chặn thay vì tự rơi về bàn giả `CURRENT_TABLE`.
5. **Test & Verify:** Dùng cookie bàn A gọi `GET /order/<id_ban_B>/status/` và `POST /order/<id_ban_B>/pay/` → trả 404/403; gửi `quantity=-1`, `quantity=999`, `notes="a"*500` → bị validate chặn/cắt chuẩn; `grep mock_data ui/ordering/` trả về 0 kết quả.

---

### `MVP-14` — Unit Test nghiệp vụ lõi & Transaction
1. **REQ & Mục tiêu:** `REQ-01..REQ-12`, `REQ-25`. Phủ unit test ≥ 80% cho models, services, state machine, RBAC.
2. **Danh sách file:**
   - `ui/ordering/tests.py` — `SỬA` — Viết `TableLockTests`, `CartTests`, `OrderSubmitTests`, `PaymentTests`, `CustomerSecurityTests`.
   - `ui/staff/tests.py` — `SỬA` — Viết `StaffAuthRBACTests`, `KitchenWorkflowTests`, `CashierWorkflowTests`, `WaiterAssignmentTests`.
3. **Test case chính:**
   - `CartTests`: thêm cùng món 2 note khác nhau tạo 2 `CartItem`; chặn `Sold Out`; chặn `qty <= 0` hoặc `> 20`.
   - `OrderSubmitTests`: idempotency cùng `request_id`; rollback khi có 1 món vừa `Sold Out`; snapshot giá giữ nguyên sau khi đổi `MenuItem.price`.
   - `PaymentTests`: đổi `CASH` → `EWALLET` chỉ giữ 1 bản ghi `Payment`; quá hạn `payment_deadline` tự chuyển `Cancelled`; `confirm_cash_payment` idempotent.
   - `WaiterAssignmentTests`: chọn Waiter on-duty ít task nhất; bỏ qua Waiter không có `StaffSession` active; không có Waiter → giữ `Unassigned`.
   - `StaffAuthRBACTests`: chặn anonymous, chặn sai role (403), Manager vào được Cashier/History (200), logout vô hiệu hóa session DB.
4. **Verify:** `python manage.py test ordering staff` pass 100% trên CI.

---

### `MVP-15` — Integration Test E2E, Concurrency & UAT MVP **(Milestone M2)**
1. **REQ & Mục tiêu:** `REQ-01..REQ-15`, `REQ-19`, `REQ-23..REQ-27`. Kiểm chứng toàn bộ luồng tích hợp và tính đúng đắn dưới truy cập đồng thời trên MySQL thật.
2. **Danh sách file:**
   - `ui/ordering/tests_integration.py` — `TẠO MỚI` — `EndToEndFlowTests` (`TestCase`) và `ConcurrencyTests` (`TransactionTestCase` + `ThreadPoolExecutor`).
3. **Test case concurrency trọng tâm:**
   - 2 thread gọi `acquire_table_lock` cùng lúc trên 1 bàn trống → đúng 1 `"ACQUIRED"`, 1 `"LOCKED_BY_OTHER"`, chỉ 1 `TableSession` active.
   - 2 thread gọi `submit_order` cùng `request_id` → đúng 1 `Order` trong DB.
   - 2 thread gọi `confirm_cash_payment` (hoặc 1 confirm + 1 `lazy_expire_if_needed`) → không bao giờ xảy ra trạng thái mâu thuẫn giữa `Order` và `Payment`.
   - 2 thread gọi `assign_waiter_if_unassigned` cho cùng 1 `Order` → chỉ 1 Waiter được gán.
4. **Verify:** Chạy `python manage.py test` trên môi trường MySQL 8 (vì SQLite không mô phỏng đúng row-level lock `SELECT ... FOR UPDATE`), kiểm tra deploy/rollback staging và nghiệm thu demo M2.

---

## Bước 3: Tổng hợp

### 3.1. Sơ đồ Sequence luồng chính E2E (MVP)

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer (Phone)
    participant O as ordering/views + services
    participant DB as MySQL 8.0
    actor K as Kitchen
    actor CA as Cashier
    actor W as Waiter
    participant S as staff/views + services

    C->>O: GET /t/{table_token}/
    O->>DB: SELECT Table FOR UPDATE + tạo TableSession (locked_by=device_token)
    O-->>C: 302 /menu/ (Set-Cookie: table_session, device_token)

    C->>O: POST /cart/add/{item_id}/ & /cart/update/{cart_item_id}/
    O->>DB: Ghi Cart, CartItem (kiểm tra is_available)
    C->>O: POST /cart/submit/ (request_id)
    O->>DB: TX: recheck giá/tồn -> INSERT Order(Pending) + OrderItems -> DELETE CartItems
    O-->>C: 302 /order/{id}/status/ (bắt đầu HTMX poll 5s)

    K->>S: GET /staff/kitchen/queue/ (poll 5s)
    S->>DB: SELECT Orders WHERE status='Pending' ORDER BY created_at
    K->>S: POST /staff/kitchen/queue/{id}/confirm/
    S->>DB: UPDATE Order SET status='Awaiting Payment', payment_deadline=now+T WHERE status='Pending'

    C->>O: Tracker poll thấy Awaiting Payment -> bấm Pay Now -> POST /order/{id}/pay/
    alt Non-cash (EWALLET / BANK_CARD)
        O->>O: SimulatedPaymentGatewayStub.charge() -> Success
        O->>DB: TX: UPSERT Payment(Success) + UPDATE Order(Paid)
    else Cash (CASH)
        O->>DB: TX: UPSERT Payment(CASH, Pending)
        CA->>S: POST /staff/cashier/{id}/confirm/
        S->>DB: TX: check < deadline -> UPDATE Payment(Success, confirmed_by) + Order(Paid)
    end

    K->>S: POST /staff/kitchen/prep/{id}/advance/ (Paid -> Preparing -> Ready)
    S->>DB: TX: UPDATE Order(Ready) + INSERT ServiceEvent + UPDATE assign Waiter ít task nhất

    W->>S: GET /staff/waiter/tasks/ (poll 5s) -> POST /staff/waiter/tasks/{id}/serve/
    S->>DB: TX: UPDATE ServiceEvent(Served) + UPDATE Order(Served)
    C->>O: Tracker poll thấy Served -> dừng polling

    CA->>S: POST /staff/history/release/{table_id}/
    S->>DB: UPDATE TableSession SET is_active=0, locked_by=NULL
```

### 3.2. Bảng File bị tác động & Điểm nóng Conflict

| File | Các Task tác động | Mức độ Conflict |
|---|---|---|
| `ui/ordering/views.py` | `MVP-06`, `MVP-07`, `MVP-08`, `MVP-09`, `MVP-12`, `MVP-13` | **Rất cao** (tách logic vào `ordering/services.py` để giảm đụng độ) |
| `ui/staff/views.py` | `MVP-05`, `MVP-07`, `MVP-08`, `MVP-09`, `MVP-12`, `MVP-13` | **Rất cao** (tách logic vào `staff/services.py`) |
| `ui/ordering/services.py` | `MVP-06`, `MVP-07`, `MVP-08`, `MVP-12` | **Cao** (chia rõ section: Session / Cart / Order / Payment) |
| `ui/staff/services.py` | `MVP-07`, `MVP-08`, `MVP-09`, `MVP-12` | **Cao** (chia rõ section: Kitchen / Cashier / Waiter / Release) |
| `ui/config/settings.py` | `MVP-02`, `MVP-03`, `MVP-13` | **Trung bình** |
| `ui/ordering/urls.py` | `MVP-06` | Thấp |
| `ui/staff/urls.py` | `MVP-05`, `MVP-12` | Trung bình |
| `ui/config/nav.py` | `MVP-05` | Thấp |
| `ui/templates/customer/partials/{cart_body,submit_bar,tracker}.html` | `MVP-10` | Thấp (nhưng phụ thuộc merge cùng `MVP-06`/`MVP-07`) |
| `ui/templates/staff/{base_staff,base_waiter}.html` | `MVP-05` | Thấp |
| `ui/templates/staff/history.html` | `MVP-10`, `MVP-12` | Trung bình |

### 3.3. Thứ tự Commit / PR đề xuất (Nhỏ, build & test độc lập)
1. **PR-01 (`MVP-01`):** Chốt `docs/04_url_htmx_contract.md`.
2. **PR-02 (`MVP-02` + `MVP-04`):** MySQL settings, 14 models + 9 indexes + migrations + `seed_demo` (build & migrate sạch trên MySQL 8).
3. **PR-03 (`MVP-03`):** Logging, `/healthz/`, CI workflow, Nginx/Gunicorn/deploy/rollback scripts (chạy song song PR-02).
4. **PR-04 (`MVP-05`):** `staff/auth.py`, `POST /staff/logout/`, RBAC toàn bộ `/staff/*` và `/staff/manage/*`, sửa 3 nút Log Out + `nav.py`.
5. **PR-05 (`MVP-06` + patch `cart_body.html` từ `MVP-10`):** `scan` → `menu` → `cart` DB thật, đổi `item_id` → `cart_item_id` đồng bộ BE+FE để không vỡ trang Cart.
6. **PR-06 (`MVP-07` + patch `submit_bar.html` từ `MVP-10`):** `cart_submit` idempotent + Kitchen Queue & Confirm DB thật.
7. **PR-07 (`MVP-08`):** `PaymentGatewayAdapter` stub + `payment` lazy-expire + Cashier Confirm Cash DB thật.
8. **PR-08 (`MVP-09` + phần còn lại `MVP-10`):** Kitchen Prep → Auto-assign Waiter → Served → Tracking DB thật + nút "Pay Now" & dừng poll ở `tracker.html`. *(Đạt Milestone M1 → chạy `MVP-11` smoke test staging).*
9. **PR-09 (`MVP-12`):** `SELECT FOR UPDATE` table lock + `release_table` theo `table_id` + cập nhật `history.html`.
10. **PR-10 (`MVP-13`):** `@require_table_session`, chống IDOR, validate đầu vào, gỡ sạch `mock_data` khỏi luồng MVP.
11. **PR-11 (`MVP-14` + `MVP-15`):** Full unit tests + integration & concurrency tests trên MySQL 8. *(Đạt Milestone M2).*

### 3.4. Rủi ro Breaking Change & Câu hỏi cần chốt trước khi code
- **Rủi ro Breaking Change:**
  1. Đổi `cart/update/<item_id>/` → `<cart_item_id>/` sẽ làm vỡ `cart_body.html` nếu PR BE và FE không đi cùng nhau (xử lý bằng cách gộp vào **PR-05**).
  2. Đổi `staff_context(role, ...)` → `staff_context(request, ...)` ảnh hưởng toàn bộ view trong `staff` và `management` (phải sửa đồng loạt trong **PR-04**).
  3. Bật `@staff_required` sẽ làm Playwright script `ui/tools/shoot.js` không vào thẳng được trang staff mà không login.
- **Câu hỏi cần chốt:**
  1. **Mâu thuẫn #1 (`status.html` / `tracker.html` thiếu nút "Pay Now"):** Đồng ý bổ sung nút **"Pay Now"** vào `tracker.html` khi `order.status == "Awaiting Payment"`?
  2. **Mâu thuẫn #3 (`payment.html` radio value):** Giữ radio value `cash` / `ewallet` / `card` ở FE rồi map sang `CASH` / `EWALLET` / `BANK_CARD` ở BE, hay đổi thẳng sang chữ hoa ở cả FE & BE?
  3. **Màn hình `history` trong MVP (`MVP-12`):** Đồng ý ở `MVP-12` chỉ nối query cơ bản (đơn hôm nay + trạng thái `table_locked` từ DB) để nút `Release table` chạy thật, còn bộ lọc nâng cao để sang `BL-08`?
  4. **Phiên bàn hết hạn/bị Release (`MVP-13`):** Hiển thị 1 trang thông báo nhẹ yêu cầu quét lại QR (tái sử dụng style `table_in_use.html`) hay trả về 403 đơn giản?
  5. **Kiểm chứng schema gốc:** Có cần đối chiếu trực tiếp tên cột trong `report/Group8_Final_Report.docx` trước khi viết `MVP-02` không?
