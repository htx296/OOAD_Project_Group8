# Giai đoạn 2: Kế hoạch Triển khai MVP-First (Cập nhật sau khi đọc Codebase `ui/`)

> **The current task division is in `06_team_tasks.md`** (it replaces the one below).

**Dự án:** QR Code-Based Dine-In Cafe Ordering System (OOAD Project – Group 8)  
**Chiến lược:** Tận dụng trực tiếp project Django 5.2 hiện có trong `ui/` (đã hoàn thiện ~85–90% giao diện FE), thay thế từng lát cắt dọc (*vertical slices*) từ dữ liệu mock in-memory sang MySQL 8.0 + Auth/RBAC thật để đạt **Walking Skeleton (M1)** sớm nhất.

> **Ghi chú về thông tin còn thiếu để estimate & phân bổ sprint:**  
> Tài liệu `report/Group8_Final_Report.docx` (§2.4.2–§2.4.3) nêu quy mô **8 thành viên / 14 tuần (7 sprints)** nhưng **không nêu số giờ làm việc/tuần của từng thành viên**. Các ước lượng dưới đây tính theo **giờ công (man-hours)**; ánh xạ sang tuần/sprint áp dụng `[GIẢ ĐỊNH]` **12 giờ/tuần/thành viên** (dự án sinh viên part-time).

---

## 1. Hiện trạng Codebase thực tế (`ui/`)

Kết quả kiểm tra toàn bộ mã nguồn trong `ui/` (`config/`, `ordering/`, `staff/`, `management/`, `templates/`):

### 1.1. Những gì ĐÃ CÓ sẵn (tái sử dụng trực tiếp)
- **Khung Django 5.2.20** với 3 apps tách bạch: `ordering` (Customer), `staff` (Login, Kitchen, Cashier, Waiter, History), `management` (Menu, Accounts, Reports); đã cấu hình `TIME_ZONE = "Asia/Ho_Chi_Minh"`, `USE_TZ = True`.
- **FE Templates (~85–90% hoàn chỉnh)**: Toàn bộ màn hình Bootstrap 5.3 + Bootstrap Icons + HTMX + Chart.js (đã vendor sẵn trong `ui/static/vendor/`), `base_staff.html` (sidebar, bottom bar mobile, confirm modal), `config/nav.py`, `ordering/templatetags/cafe.py`.
- **Cơ chế HTMX nền tảng trong `templates/base.html`**: Đã có sẵn `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'`, toast tự động cho `htmx:responseError` & `htmx:sendError` (mất mạng), và khóa nút double-submit (`data-loading-text`).

### 1.2. Những gì ĐANG LÀ MOCK / THIẾU / LỖI (0% Backend & DB thật)
- **Database & Dependencies = 0%**: Cả 3 file `models.py` (`ordering`, `staff`, `management`) đều trống; `settings.py` dùng `sqlite3`; `requirements.txt` mới chỉ có `Django==5.2.20` (thiếu `mysqlclient`, `APScheduler`, `qrcode`, `Pillow`, `gunicorn`).
- **3 bản copy mock tách biệt trong RAM**: `ordering/views.py` (`_CART`), `staff/views.py` (`ORDERS`, `ITEMS`, `LOCKED_TABLES`, `STATE`), `management/views.py` (`ITEMS`, `CATS`, `STAFF`) không dùng chung dữ liệu → đơn đặt ở `ordering` không hiện ở `staff`, sửa menu ở `management` không đổi ở `ordering`.
- **Auth & RBAC = 0%**:
  - `staff/views.py:login()` không tạo session, chỉ `redirect` → **ai gõ thẳng `/staff/*` hoặc `/staff/manage/*` đều vào được không cần đăng nhập**.
  - `base_staff.html` nút Log Out chỉ là link `GET /staff/login/` (chưa có `POST /staff/logout/`).
  - `config/nav.py:staff_context()` hardcode `DEMO_USERS[role]`; `staff/views.py` dùng `?as=manager`, hardcode `waiter="Lan"`, `history_detail` hardcode role `"Cashier"`.
- **Lỗi/Thiếu cụ thể trong code `ui/` cần sửa ở MVP**:
  1. `ordering/urls.py` & `cart_body.html` đang dùng `item_id` → nếu thêm cùng 1 món với 2 ghi chú khác nhau, `cart_update` ghi đè cả 2 dòng. Cần đổi sang `cart_item_id`.
  2. `submit_bar.html` & `ordering/views.py:cart_submit()` chưa có hidden `request_id` (idempotency) và mới chỉ `redirect` sang `order_id=1052`.
  3. `ordering/views.py:scan()` hardcode cookie `table_session` không có `HttpOnly`/`SameSite`, không kiểm tra `table_token` hay lock bàn trong DB.
  4. `ordering/views.py:payment()` chưa tạo/cập nhật bản ghi `payments`, chưa có `PaymentGatewayAdapter` stub.
  5. `templates/customer/partials/tracker.html` có `hx-trigger="every 5s"` nhưng **không dừng polling** khi đơn ở trạng thái cuối (`Served`/`Rejected`/`Cancelled`) và chưa có nhánh hiển thị `Cancelled`.
  6. `staff/views.py:release_table()` dùng `<str:table>` + dict `LOCKED_TABLES` thay vì `table_id` + DB `table_sessions`.
  7. **Tests = 0%**: Cả 3 file `tests.py` đều trống.

---

## 2. Luồng chính (Happy Path) & Sơ đồ End-to-End

```mermaid
flowchart LR
    subgraph FE["FE sẵn có trong ui/templates/ (chỉ patch nhẹ)"]
        F1["1. QR / Menu / Cart\n(menu.html, cart_body.html, submit_bar.html)"]
        F2["2. Kitchen Queue\n(kitchen_queue.html, queue_list.html)"]
        F3["3. Payment & Cashier\n(payment.html, cashier.html)"]
        F4["4. Prep & Waiter\n(kitchen_prep.html, waiter_tasks.html)"]
        F5["5. Status & Release\n(tracker.html, history.html)"]
    end

    subgraph API["Django Views & URLs (ui/ordering, ui/staff)"]
        A1["GET /t/{table_token}/\nPOST /cart/add|update|remove/\nPOST /cart/submit/ (request_id)"]
        A2["POST /staff/kitchen/queue/{id}/confirm/"]
        A3["POST /order/{id}/pay/\nPOST /staff/cashier/{id}/confirm/"]
        A4["POST /staff/kitchen/prep/{id}/advance/\nPOST /staff/waiter/tasks/{id}/serve/"]
        A5["GET /order/{id}/status/tracker/ (poll 5s)\nPOST /staff/history/release/{table_id}/"]
    end

    subgraph SVC["Service / Controller Layer (Viết mới thay mock)"]
        S1["C_SessionController\nC_MenuController\nC_CartController\nC_OrderController"]
        S2["C_ReviewController"]
        S3["C_PaymentController"]
        S4["C_PreparationController\nC_AssignmentService\nC_ServiceController"]
        S5["C_TrackingController\nC_HistoryController"]
    end

    subgraph DB["DB (MySQL 8.0 via Django ORM)"]
        D1[("tables, table_sessions\nmenu_items, carts, cart_items\norders, order_items")]
        D2[("orders\n(Awaiting Payment,\npayment_deadline)")]
        D3[("payments (UNIQUE order_id)\norders (Paid)")]
        D4[("orders (Preparing→Ready→Served)\nservice_events (waiter_id, served_at)")]
        D5[("table_sessions\n(locked_by=NULL, is_active=0)")]
    end

    subgraph INT["Tích hợp / Background"]
        I1["PaymentGatewayAdapter\n(MVP: Mock/Stub Non-cash)"]
        I2["APScheduler\n(MVP: Lazy-check;\nPhase 2: Cron thật)"]
    end

    F1 --> A1 --> S1 --> D1
    D1 --> F2 --> A2 --> S2 --> D2
    D2 --> F3 --> A3 --> S3 --> D3
    S3 -.-> I1
    S2 -.-> I2
    D3 --> F4 --> A4 --> S4 --> D4
    D4 --> F5 --> A5 --> S5 --> D5
```

---

## 3. Phân chia phạm vi & Cảnh báo hạng mục bắt buộc giữ trong MVP

### 3.1. Cảnh báo hạng mục KHÔNG ĐƯỢC HOÃN
| Hạng mục | Rủi ro nếu hoãn sang Phase 2 | Quyết định |
|---|---|---|
| **Schema DB 14 bảng mở rộng được + 9 indexes** | Breaking migration & phải sửa lại ORM/query toàn dự án ở Phase 2. | **Giữ trong MVP** (`MVP-02`) |
| **Auth session thật & RBAC decorator trên toàn bộ `/staff/*`** | Hiện tại codebase `ui/` **mở toang không cần login** — lỗ hổng bảo mật nghiêm trọng. | **Giữ trong MVP** (`MVP-05`) |
| **Chống IDOR phiên bàn (`table_session` cookie HttpOnly)** | Khách bàn A xem/thanh toán đơn bàn B. | **Giữ trong MVP** (`MVP-13`) |
| **Idempotency (`request_id` UNIQUE) & Atomic conditional updates** | Trùng đơn khi double-tap; sai trạng thái/tiền khi Kitchen & Cashier thao tác đồng thời. | **Giữ trong MVP** (`MVP-07`, `MVP-08`, `MVP-09`) |
| **Sửa `cart_body.html` & URL sang `cart_item_id`, QR dùng `table_token`** | Code hiện tại lỗi ghi đè dòng giỏ hàng khi trùng món khác note; đổi sau phải sửa cả FE/BE và in lại QR. | **Giữ trong MVP** (`MVP-01`, `MVP-06`) |
| **Thu thập tên/SĐT khách (`contact.html`) + Job xóa 7 ngày** | Thu thập dữ liệu cá nhân mà chưa có job xóa 7 ngày sẽ vi phạm Luật 91/2025/QH15. | **Hoãn cả 2 sang Phase 2** (bỏ qua `contact.html` trong luồng `scan()` của MVP). |

### 3.2. Milestone MVP
| Milestone | Mục tiêu & Điều kiện Demo / Kiểm thử | Các task | Thời điểm `[GIẢ ĐỊNH]` 12h/tuần |
|---|---|---|---|
| **M0 — Contract & DB Foundation** | Chốt URL/HTMX contract trên `ui/`, migration 14 bảng trên MySQL 8 + rollback chạy sạch, staging HTTPS + CI + logging sẵn sàng, `seed_demo` thay `mock_data`. | `MVP-01` → `MVP-04` | Cuối Tuần 2 (Sprint 1) |
| **M1 — Walking Skeleton** | **Thông luồng chính E2E trên DB thật** (quét QR → Menu → Cart → Submit → Kitchen Confirm → Pay Stub/Cash → Prep → Waiter Served → Tracking), **deploy được lên staging HTTPS**. | `MVP-05` → `MVP-11` | Cuối Tuần 3–4 (Sprint 2) |
| **M2 — MVP Demoable** | Khóa bàn chống race (`SELECT FOR UPDATE` + *"Table in use"* + `release_table`), RBAC/IDOR hardening, gỡ sạch `mock_data` khỏi luồng MVP, unit + integration + concurrency test pass 100%. | `MVP-12` → `MVP-15` | Cuối Tuần 5 (Sprint 3) |

---

## 4. Bảng Task MVP (Cập nhật theo Codebase `ui/`, tối đa 16h/task)

| ID | Module | Tên task | Mô tả | Loại | Ưu tiên | REQ liên quan | Phụ thuộc | Tiêu chí hoàn thành | Estimate (giờ) | Người phụ trách đề xuất |
|---|---|---|---|---|---|---|---|---|---|---|
| **MVP-01** | Core / Contract | Chốt URL/HTMX Contract trên codebase `ui/` | Rà soát `ordering/urls.py`, `staff/urls.py`, `management/urls.py`; chốt đổi cart sang `cart_item_id`, thêm `POST /staff/logout/`, đổi `release_table` sang `table_id`, chuẩn hóa `payments.method` (`CASH`/`EWALLET`/`BANK_CARD`), thống nhất bỏ `?demo=`/`?as=manager` trên luồng thật. | BE | P0 | REQ-01..REQ-16 | — | Contract URL/HTMX được Tech Lead duyệt; FE & BE làm song song không xung đột. | 6 | Tech Lead |
| **MVP-02** | Core / DB | Cấu hình MySQL 8, Models & Migrations (14 bảng) | Cập nhật `ui/requirements.txt` (`mysqlclient`, `qrcode`, `Pillow`, `gunicorn`), tách `settings.py` (env vars, MySQL 8, `ALLOWED_HOSTS`), viết 14 Django models vào `ordering`/`staff`/`management/models.py` đúng §4.3.2 (9 indexes, timeout 2h, bỏ `assigned_waiter_id` thừa) + migrations. | DB | P0 | REQ-20, REQ-25 | MVP-01 | `migrate` & rollback chạy sạch trên MySQL 8.0; schema khớp 100% §4.3.2. | 14 | Prog-1 (BE/DB) |
| **MVP-03** | Core / DevOps | Setup Staging, CI, Structured Logging & Rollback | Cấu hình Nginx HTTPS + Gunicorn + MySQL 8 cho `ui/`, bật `LOGGING` (file/JSON, không log password), CI chạy `manage.py check` & tests, script deploy + rollback (`mysqldump` + git tag). | DevOps | P0 | REQ-21, REQ-24, REQ-27 | — | Staging HTTPS chạy `ui/`; test thành công 1 chu kỳ deploy → rollback; log lỗi ghi đúng định dạng. | 12 | Tech Lead |
| **MVP-04** | Core / DB | Seed dữ liệu khởi tạo (`seed_demo`) & sinh QR token | Viết management command thay `config/mock_data.py`: tạo 4 `roles`, 4 tài khoản mẫu (mật khẩu băm), 10 `tables` kèm `table_token` ngẫu nhiên + QR PNG (`qrcode`), 3 `categories`, 10 `menu_items` (gồm 1 món `Sold Out` để test). | DB | P0 | REQ-01, REQ-02, REQ-15 | MVP-02 | `manage.py seed_demo` chạy idempotent; quét được QR mở đúng URL bàn. | 6 | Prog-1 (BE/DB) |
| **MVP-05** | Auth & RBAC | Thay Auth giả bằng `staff_sessions` & RBAC thật | Sửa `staff/views.py:login()`, thêm `POST /staff/logout/` (hủy session DB), thay `DEMO_USERS` trong `config/nav.py` bằng `request.staff_user`, thêm RBAC decorator bảo vệ toàn bộ `/staff/*` và `/staff/manage/*` (Manager kế thừa Cashier), đổi nút Log Out ở `base_staff.html` sang form POST. | BE | P0 | REQ-15, REQ-23, REQ-24 | MVP-02 | Truy cập `/staff/*` chưa login chuyển về `/staff/login/`; sai role trả 403; logout hủy session DB. | 12 | Prog-2 (BE/HTMX) |
| **MVP-06** | Customer (Lát cắt 1) | Thay `_CART` mock bằng DB thật (`scan` → `menu` → `cart`) | Sửa `ordering/views.py` (`scan`, `menu`, `item_detail`, `cart`, `cart_add`, `cart_update`, `cart_remove`) dùng MySQL thật (`tables`, `table_sessions`, `menu_items`, `carts`, `cart_items`); bỏ redirect sang `contact` ở MVP; đổi `ordering/urls.py` & `cart_body.html` sang `cart_item_id`. | BE | P0 | REQ-01, REQ-02, REQ-03 | MVP-01, MVP-02, MVP-04 | Quét QR tạo session thật; sửa/xóa 2 dòng cùng món khác `note` không ghi đè nhau; chặn món `Sold Out`. | 14 | Prog-2 (BE/HTMX) |
| **MVP-07** | Order & Kitchen (Lát cắt 2) | Thay `cart_submit` & Kitchen Queue mock bằng DB transaction | Sửa `ordering/views.py:cart_submit` (1 transaction: recheck giá/còn hàng + `request_id` UNIQUE + snapshot `order_items` + clear cart) & `staff/views.py` (`kitchen_queue`, `kitchen_confirm` atomic `Pending → Awaiting Payment`, set `payment_deadline`). | BE | P0 | REQ-04, REQ-08, REQ-25 | MVP-05, MVP-06 | Đơn đặt từ điện thoại hiện ngay trên Kitchen Queue từ MySQL; double-tap không trùng; Confirm nguyên tử. | 14 | Prog-1 (BE/DB) |
| **MVP-08** | Payment (Lát cắt 3) | `PaymentGatewayAdapter` Stub & Cashier Confirm Cash thật | Tạo `PaymentGatewayAdapter` (stub non-cash trả `Success`); sửa `ordering/views.py:payment` (tạo/cập nhật 1 `payments` duy nhất, lazy-check `now < deadline`) & `staff/views.py` (`cashier`, `cashier_confirm` atomic lưu `confirmed_by_staff_id`, `paid_at`, chuyển `Paid`). | BE | P0 | REQ-05, REQ-12, REQ-25 | MVP-07 | Non-cash stub chuyển `Paid` ngay; `Cash` hiện trên Cashier thật & xác nhận chuyển `Paid`; quá hạn bị chặn. | 12 | Prog-2 (BE/HTMX) |
| **MVP-09** | Prep, Serve & Track (Lát cắt 4) | Kitchen Prep → Gán Waiter (`service_events`) → Served → Tracking | Sửa `staff/views.py` (`kitchen_prep`, `kitchen_prep_advance` bỏ hardcode `"Lan"` → tạo `service_events` & `assignIfUnassigned`), `waiter_tasks` & `waiter_serve` (đọc `request.staff_user`, `Ready → Served` 1 transaction), `ordering/views.py:status`/`status_tracker` đọc DB thật. | BE | P0 | REQ-07, REQ-09, REQ-11, REQ-25 | MVP-08 | Thông trọn luồng `Paid → Preparing → Ready → Served` trên DB thật; màn hình khách hiển thị đúng tiến độ. | 14 | Prog-1 (BE/DB) |
| **MVP-10** | FE Patch | Patch Template `ui/` khớp dữ liệu thật & Polling | Sửa nhỏ template sẵn có: thêm hidden `request_id` ở `submit_bar.html`, dừng `hx-trigger="every 5s"` ở trạng thái cuối + thêm khối `Cancelled` trong `tracker.html`, hiển thị hướng dẫn Cash & cảnh báo đổi giá/hết món ở `payment.html` & `cart.html`, gỡ `?demo=`/`?as=manager`. | FE | P0 | REQ-04..REQ-08, REQ-19, REQ-22 | MVP-01 | Không còn dữ liệu demo cứng; tracker tự dừng poll khi kết thúc; mobile/tablet hiển thị sạch. | 10 | Prog-3 (FE/UI) |
| **MVP-11** | QA / DevOps | Deploy Walking Skeleton lên Staging & Smoke Test E2E **(M1)** | Deploy bản M1 lên staging HTTPS, chạy `seed_demo`, test E2E luồng chính từ điện thoại thật + laptop, kiểm tra log lỗi & bản ghi DB. | QA | P0 | REQ-01..REQ-12 | MVP-03, MVP-09, MVP-10 | Demo thông luồng E2E trên staging HTTPS không lỗi 500; ghi nhận defect list (nếu có). | 8 | Analyst-1 (QA/BA) |
| **MVP-12** | Table Lock | Chống Race Lock bàn (`SELECT FOR UPDATE`) & `release_table` thật | Nâng cấp `ordering/views.py:scan` dùng `SELECT ... FOR UPDATE` trên `tables` + cookie `device_token` (HttpOnly), chuyển hướng `table_in_use.html` khi thiết bị khác giữ lock; sửa `staff/views.py:release_table` dùng `table_id` + DB `table_sessions` (cảnh báo nếu đơn chưa `Paid`). | BE | P0 | REQ-01, REQ-13, REQ-25 | MVP-06, MVP-07 | 2 điện thoại quét cùng lúc chỉ 1 giữ lock; máy 2 thấy *"Table in use"*; Cashier nhả bàn mở lại ngay. | 10 | Prog-2 (BE/HTMX) |
| **MVP-13** | Security | Hardening RBAC, chống IDOR phiên bàn & Validate đầu vào | Ép kiểm tra `order.table_session_id == cookie.table_session` (HttpOnly/SameSite/Secure) trên mọi endpoint `ordering`; validate `qty <= 20`, `notes <= 255`, `table_token`; rà soát loại bỏ hoàn toàn import `config/mock_data.py` khỏi luồng MVP. | BE | P0 | REQ-23, REQ-24 | MVP-09, MVP-12 | Test tiêu cực IDOR/RBAC/payload sai trả 403/400, không rò dữ liệu; 0 phụ thuộc `mock_data` ở MVP. | 10 | Tech Lead |
| **MVP-14** | QA | Unit Test nghiệp vụ lõi & Transaction | Viết unit test vào `ordering/tests.py` & `staff/tests.py` (hiện đang trống): Order state machine, `request_id` idempotency, `cart_item_id`, `PaymentGatewayAdapter`, `assignIfUnassigned`, RBAC 4 vai trò. | QA | P0 | REQ-01..REQ-12, REQ-25 | MVP-09, MVP-12 | 100% test pass trên CI; coverage service/model lõi ≥ 80%. | 12 | Prog-1 (BE/DB) |
| **MVP-15** | QA | Integration Test E2E, Concurrency & UAT MVP **(M2)** | Chạy integration test luồng chính + test đồng thời (quét bàn/confirm/pay/assign cùng lúc), kiểm tra log & rollback staging, nghiệm thu bàn giao M2. | QA | P0 | REQ-01..REQ-15, REQ-19, REQ-23..REQ-27 | MVP-11, MVP-13, MVP-14 | 100% test case E2E, security & concurrency pass; ký nghiệm thu demo M2. | 12 | Analyst-2 (QA/BA) |

### Tổng Estimate & Đường găng (Critical Path) của MVP
- **Tổng estimate MVP:** **166 giờ** (15 tasks; mỗi task 6–14 giờ, giảm **28 giờ** so với kế hoạch chưa đọc codebase nhờ tái sử dụng ~85–90% FE templates sẵn có trong `ui/`).
- **Đường găng đến Walking Skeleton (M1):**  
  `MVP-01 (6h)` → `MVP-02 (14h)` → `MVP-04 (6h)` → `MVP-06 (14h)` → `MVP-07 (14h)` → `MVP-08 (12h)` → `MVP-09 (14h)` → `MVP-11 (8h)` = **88 giờ**.
- **Đường găng toàn MVP (đến M2):**  
  `MVP-01 (6h)` → `MVP-02 (14h)` → `MVP-04 (6h)` → `MVP-06 (14h)` → `MVP-07 (14h)` → `MVP-08 (12h)` → `MVP-09 (14h)` → `MVP-14 (12h)` → `MVP-15 (12h)` = **104 giờ**.
- **Chạy song song:**
  - `MVP-03` (DevOps) chạy song song từ ngày 1 với `MVP-01`/`MVP-02`.
  - Sau `MVP-01` (6h), `MVP-10` (FE patch) chạy song song hoàn toàn với nhánh BE (`MVP-02` → `MVP-09`).
  - `MVP-05` (Auth/RBAC) chạy song song với `MVP-04` + `MVP-06`.
  - `MVP-12`, `MVP-13`, `MVP-14` chạy song song sau khi nhánh BE lõi hoàn tất `MVP-07`/`MVP-09`.

---

## 5. Bảng Backlog Phase 2 và Phase 3 (Đối chiếu code `ui/` hiện có)

| ID | Phase | Hạng mục bị hoãn (và file `ui/` liên quan) | REQ liên quan | Rủi ro khi chưa làm | Cách xử lý tạm trong MVP | Thời điểm cần làm |
|---|---|---|---|---|---|---|
| **BL-01** | Phase 2 | **APScheduler thật**: cài `APScheduler`, chạy tiến trình riêng cho `expireUnpaidOrders`, `releaseExpiredLocks` (2h), `retryWhenAvailable` | REQ-06, REQ-11, REQ-13, REQ-19 | Đơn quá hạn không tự đổi sang `Cancelled` khi không có request; bàn quên nhả không tự giải phóng. | Kiểm tra quá hạn khi khách/Cashier thao tác (`lazy-check`); Cashier bấm `Release table` thủ công. | Sprint 4 (ngay sau M2) |
| **BL-02** | Phase 2 | **Kitchen Reject kèm lý do** (`staff/views.py:kitchen_reject` chuyển từ mock sang DB) & hiển thị lý do trên `tracker.html` | REQ-07, REQ-08 | Kitchen không từ chối được đơn hết nguyên liệu trên hệ thống. | Chỉ chạy nhánh Confirm trong MVP; hết món báo miệng trong demo M1/M2. | Sprint 4 |
| **BL-03** | Phase 2 | **Kitchen cập nhật `Available / Sold Out`** (`staff/views.py:availability*` chuyển từ `ITEMS` dict sang DB) | REQ-10 | Không tắt được món hết hàng trong ca làm việc. | `seed_demo` tạo sẵn 1 món `is_available=False` để test chặn thêm giỏ. | Sprint 4 |
| **BL-04** | Phase 2 | **Waiter logout/deactivate trả task về `Unassigned`** & phân công lại + hiển thị task `Unassigned` trong `waiter_tasks` | REQ-11, REQ-15 | Waiter nghỉ ca đột xuất làm treo đơn `Ready`. | Demo MVP đảm bảo có Waiter on-duty; bổ sung reassignment ở Phase 2. | Sprint 4 |
| **BL-05** | Phase 2 | **Manager CRUD Menu & Category** (`management/views.py` thay `ITEMS`/`CATS` dict bằng DB + thêm upload/validate file ảnh thay cho icon cứng) | REQ-14 | Quán chưa tự thêm/sửa/ẩn mềm món và danh mục qua web. | Dùng dữ liệu từ `seed_demo` hoặc Django Admin trong MVP. | Sprint 5 |
| **BL-06** | Phase 2 | **Manager CRUD Staff Accounts** (`management/views.py` thay `STAFF` dict bằng DB + **bổ sung form/route tạo mới & sửa `username`/`full_name`** đang thiếu trong `ui/` + `invalidateAll` + chặn tự khóa Manager cuối cùng) | REQ-15 | Không tạo/sửa tài khoản trên UI; tắt tài khoản chưa đá session ngay. | Dùng 4 tài khoản mẫu từ `seed_demo` trong MVP. | Sprint 5 |
| **BL-07** | Phase 2 | **Form nhập tên/SĐT tùy chọn** (`ordering/views.py:contact` lưu DB thật) + **Job xóa sau 7 ngày (`purgeContactData`)** + hiển thị contact chỉ cho Manager trong `history_detail` | REQ-01, REQ-13, REQ-17, REQ-26 | Không lưu SĐT liên hệ khách khi khiếu nại *(hoãn cùng lúc để tuân thủ Luật 91/2025/QH15)*. | `scan()` chuyển thẳng sang `menu` (bỏ qua bước optional `contact`). | Sprint 5 |
| **BL-08** | Phase 2 | **Lịch sử đơn hàng & lọc đầy đủ** (`staff/views.py:history*` thay `ORDERS` mock bằng DB thật, bỏ `?as=manager`, bổ sung nhiều đơn/1 phiên bàn, polling Cashier/Prep/History) | REQ-13, REQ-19 | Cashier/Manager chưa lọc được lịch sử theo ngày/trạng thái/phương thức. | MVP chỉ có danh sách đơn Cash đang chờ (`cashier.html`) và `release_table`. | Sprint 5–6 |
| **BL-09** | Phase 2 | **Báo cáo bán hàng & Chart.js** (`management/views.py:reports*` thay `random.Random(7)` bằng SQL aggregate thật trên `orders`/`payments`) | REQ-16 | Manager chưa có số liệu doanh thu/món bán chạy thật. | Xem dữ liệu trực tiếp qua DB/Admin trong MVP. | Sprint 6 |
| **BL-10** | Phase 3 | **Shared `menuCache`** (Redis/Memcached/DB cache) có invalidation tức thời + TTL 60s cho đa worker Gunicorn | REQ-02, REQ-18 | Tải đọc menu cao dồn vào MySQL khi nhiều khách quét QR cùng lúc. | Query trực tiếp MySQL có index `menu_items(category_id, is_active)`. | Sprint 6–7 |
| **BL-11** | Phase 3 | **Load Test & Tuning** (50 bàn, 150 sessions, 300 rpm, p95 < 2s), backup DB tự động hàng đêm, monitoring uptime 99.5% | REQ-18, REQ-20, REQ-21 | Chưa kiểm chứng chịu tải giờ cao điểm và phục hồi DB tự động. | Backup thủ công trước mỗi đợt deploy staging. | Sprint 7 |
| **BL-12** | Phase 3 | **Polish UI/UX & dọn dẹp codebase**: xóa hoàn toàn `config/mock_data.py`, quyết định giữ/bỏ `cart_restore` (Undo toast) & `reports_export` (CSV) ngoài tài liệu, tối ưu low-bandwidth | REQ-22, REQ-27 | Còn file mock thừa trong repo; UX mạng yếu chưa tối ưu tối đa. | Giữ `ui/static/vendor/` nhẹ có sẵn trong MVP. | Sprint 7 |
| **BL-13** | Phase 3 / Post-Release | **Could-have & Thay Stub**: thay `PaymentGatewayStub` bằng VNPay/MoMo/VietQR thật; nâng cấp WebSocket (Django Channels); so sánh kỳ nâng cao | *(Could have / Out-of-scope §5.2)* | Không có thanh toán thật; độ trễ polling 5s. | Dùng `PaymentGatewayStub` sau `PaymentGatewayAdapter` & HTMX polling 5s. | Sau 14 tuần (hoặc cuối Sprint 7 nếu dư thời gian) |

---

## 6. Tóm tắt thay đổi sau khi đọc Codebase `ui/`

| Hạng mục | Trước khi đọc codebase (194h) | Sau khi đọc codebase `ui/` (166h) | Lý do thay đổi |
|---|---|---|---|
| **FE Templates (`MVP-07`, `MVP-11`, `MVP-14` cũ)** | 34h (xây/ghép lại giao diện Customer, Staff & gắn polling từ đầu) | **10h** (gộp thành `MVP-10` — chỉ patch nhỏ template sẵn có) | `ui/templates/` đã có ~85–90% giao diện, Bootstrap 5, HTMX, CSRF header, error toasts, confirm modal và `hx-trigger="every 5s"`. |
| **Chiến lược khởi tạo project** | Dựng Django project mới song song | **Refactor trực tiếp trên `ui/`**, thay dần 3 dict mock sang MySQL | Giữ nguyên layout chuẩn, tránh tốn công đồng bộ lại 30+ template HTML. |
| **Bổ sung hạng mục phát hiện từ code thật** | Chưa rõ mức độ rỗng của Auth & lỗi `cart_update` | Đưa vào P0: **vá lỗ hổng mở toang `/staff/*`**, thêm `POST /staff/logout/`, sửa bug ghi đè giỏ hàng (`item_id` → `cart_item_id`), thêm `request_id` vào `submit_bar.html`, dừng poll ở `tracker.html` | Trực tiếp giải quyết các lỗi & khoảng trống thực tế đang tồn tại trong `ui/`. |
| **Quản lý tài khoản (Phase 2 — `BL-06`)** | Giả định UI đã có đủ CRUD | Ghi rõ phải **bổ sung form/route tạo mới & sửa `username`/`full_name`** | `management/urls.py` hiện mới có đổi role, đổi mật khẩu, toggle active — thiếu Create/Edit theo UC14. |
| **Tổng thời gian & Đường găng MVP** | 194h (đường găng 108h; M1: 90h) | **166h (đường găng 104h; M1: 88h)** | Giảm **28 giờ** nhờ tận dụng FE sẵn có, tập trung nguồn lực vào BE/DB/Auth/Test đang ở mức 0%. |

---

## 7. Kiểm tra chéo độ phủ REQ & Khả thi Deadline

- **Độ phủ REQ:** 27/27 yêu cầu (`REQ-01` → `REQ-27`) đều có task gắn cụ thể trong MVP hoặc Backlog Phase 2/3 và có phương án kiểm thử (`MVP-11`, `MVP-13`, `MVP-14`, `MVP-15`, `BL-11`).
- **Tính khả thi deadline (14 tuần):** Với `[GIẢ ĐỊNH]` 12h/tuần/thành viên và đã có sẵn ~85–90% FE trong `ui/`, **MVP (166h) hoàn toàn khả thi trong 4–5 tuần**, để lại **9–10 tuần** cho Phase 2 & Phase 3 cốt lõi (Must + Should). Vẫn đề xuất **cắt/hoãn `BL-13` (Could have: WebSocket Django Channels, so sánh kỳ nâng cao)** để đảm bảo chất lượng kiểm thử và bảo vệ deadline.
