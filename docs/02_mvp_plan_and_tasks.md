# Giai đoạn 2: Kế hoạch Triển khai MVP-First & Bảng Task

**Dự án:** QR Code-Based Dine-In Cafe Ordering System (OOAD Project – Group 8)  
**Chiến lược:** MVP-first theo lát cắt dọc (*vertical slices*), mục tiêu thông luồng end-to-end (*walking skeleton*) sớm nhất trên môi trường staging; edge case, luồng phụ và tối ưu hiệu năng bổ sung ở Phase 2 và Phase 3.

> **Ghi chú về thông tin còn thiếu để estimate & phân bổ sprint:**  
> Tài liệu `report/Group8_Final_Report.docx` (§2.4.2–§2.4.3) nêu quy mô **8 thành viên / 14 tuần (7 sprints)** nhưng **không nêu số giờ làm việc/tuần của từng thành viên**. Các ước lượng dưới đây tính theo **giờ công (man-hours)**; ánh xạ sang tuần/sprint áp dụng `[GIẢ ĐỊNH]` **12 giờ/tuần/thành viên** (mô hình dự án sinh viên part-time) và cần điều chỉnh khi có năng lực thực tế.

---

## 1. Luồng chính (Happy Path) & Sơ đồ End-to-End

Luồng chính quan trọng nhất là **vòng đời đơn hàng tại bàn (Dine-In Order Lifecycle)**: từ lúc khách quét mã QR đặt món đến khi thanh toán, chế biến, phục vụ xong và Cashier giải phóng bàn.

```mermaid
flowchart LR
    subgraph FE["FE (Django Templates + Bootstrap 5 + HTMX)"]
        F1["1. Quét QR / Chọn món / Giỏ hàng\n(V_OrderingWebsite, V_MenuPage, V_CartPage)"]
        F2["2. Kitchen duyệt đơn\n(V_OrderReviewPage)"]
        F3["3. Thanh toán & Xác nhận Cash\n(V_PaymentPage, V_CashierPage)"]
        F4["4. Chế biến & Phục vụ\n(V_PreparationPage, V_ServiceTaskPage)"]
        F5["5. Theo dõi & Nhả bàn\n(V_OrderStatusPage, V_HistoryPage)"]
    end

    subgraph API["API / URL Layer (Django Views + HTMX)"]
        A1["GET /t/{table_token}/\nPOST /cart/add|update|remove/\nPOST /cart/submit/"]
        A2["POST /staff/kitchen/queue/{id}/confirm/"]
        A3["POST /order/{id}/pay/\nPOST /staff/cashier/{id}/confirm/"]
        A4["POST /staff/kitchen/prep/{id}/advance/\nPOST /staff/waiter/tasks/{id}/serve/"]
        A5["GET /order/{id}/status/tracker/ (poll 5s)\nPOST /staff/history/release/{table}/"]
    end

    subgraph SVC["Service / Controller Layer"]
        S1["C_SessionController\nC_MenuController\nC_CartController\nC_OrderController"]
        S2["C_ReviewController"]
        S3["C_PaymentController"]
        S4["C_PreparationController\nC_AssignmentService\nC_ServiceController"]
        S5["C_TrackingController\nC_HistoryController"]
    end

    subgraph DB["DB (MySQL 8.0 via Django ORM)"]
        D1[("tables, table_sessions\nmenu_items, carts, cart_items\norders, order_items")]
        D2[("orders\n(status=Awaiting Payment,\npayment_deadline)")]
        D3[("payments (UNIQUE order_id)\norders (status=Paid)")]
        D4[("orders (Preparing→Ready→Served)\nservice_events (waiter_id, served_at)")]
        D5[("table_sessions\n(locked_by=NULL, is_active=0)")]
    end

    subgraph INT["Hệ thống tích hợp / Background"]
        I1["PaymentGatewayAdapter\n(MVP: Mock/Stub Non-cash)"]
        I2["APScheduler\n(MVP: Lazy check / Stub;\nPhase 2: Cron thật)"]
    end

    F1 --> A1 --> S1 --> D1
    D1 --> F2 --> A2 --> S2 --> D2
    D2 --> F3 --> A3 --> S3 --> D3
    S3 -.-> I1
    S2 -.-> I2
    D3 --> F4 --> A4 --> S4 --> D4
    D4 --> F5 --> A5 --> S5 --> D5
```

**Mô tả từng bước của Happy Path:**
1. **Khởi tạo phiên & Chọn món**: `Customer` quét QR → `GET /t/{table_token}/` → `C_SessionController.startSession()` tạo `table_sessions` + chiếm `locked_by` → `C_MenuController` trả món đang `is_active=1` → `C_CartController` thêm/sửa/xóa `cart_items` theo `cart_item_id`.
2. **Gửi đơn**: `Customer` bấm Submit → `POST /cart/submit/` kèm `request_id` → `C_OrderController.submitOrder()` mở **1 DB transaction**: kiểm tra lại giá/còn hàng, tạo `orders` (`Pending`, `UNIQUE request_id`), copy snapshot sang `order_items`, xóa `cart_items`.
3. **Kitchen duyệt đơn**: `Kitchen` (đã login, RBAC verified) mở hàng đợi → `POST /staff/kitchen/queue/{id}/confirm/` → `C_ReviewController.confirmOrder()` chạy conditional update `Pending → Awaiting Payment`, ghi `payment_deadline = now + T` (mặc định 10 phút).
4. **Thanh toán**:
   - *Non-cash*: `Customer` chọn `EWALLET`/`BANK_CARD` → `POST /order/{id}/pay/` → `C_PaymentController.pay()` gọi `PaymentGatewayAdapter` (MVP dùng **stub** trả `Success`), tạo `payments` (`Success`) và chuyển `orders` → `Paid` trong 1 transaction.
   - *Cash*: `Customer` chọn `CASH` → tạo `payments` (`Pending`) → `Cashier` bấm xác nhận (`POST /staff/cashier/{id}/confirm/`) → `C_PaymentController.confirmCashPayment()` kiểm tra nguyên tử `now < payment_deadline`, lưu `confirmed_by_staff_id`, `paid_at`, chuyển `orders` → `Paid`.
5. **Chế biến & Phục vụ**: `Kitchen` bấm `Start Preparing` (`Paid → Preparing`) rồi `Mark Ready` (`Preparing → Ready`) → `C_AssignmentService.assignWaiter()` tạo `service_events` và gán Waiter on-duty ít task nhất (`WHERE waiter_id IS NULL`) → `Waiter` mang món và bấm `Confirm Served` → cập nhật `served_at` và `orders.status = Served` trong 1 transaction.
6. **Theo dõi & Nhả bàn**: `Customer` poll `/order/{id}/status/tracker/` mỗi 5s thấy trạng thái cập nhật đến `Served` (rồi dừng poll); khi khách rời đi, `Cashier` bấm `Release table` → `C_HistoryController.releaseTable()` giải phóng `locked_by`.

---

## 2. Phân chia phạm vi: MVP vs Phase 2 vs Phase 3

### 2.1. Cảnh báo hạng mục KHÔNG ĐƯỢC HOÃN (bắt buộc giữ trong MVP)

| Hạng mục | Rủi ro nếu hoãn sang Phase 2 | Quyết định |
|---|---|---|
| **Schema DB mở rộng được (đủ 14 bảng/cột cốt lõi & 9 indexes)** | Phải viết breaking migration, sửa lại model/query toàn hệ thống ở Phase 2. | **Giữ trong MVP** (`MVP-02`) |
| **Idempotency (`orders.request_id` UNIQUE) & Atomic conditional updates** | Double-tap tạo đơn trùng; 2 nhân viên bấm cùng lúc gây sai trạng thái/sai doanh thu. | **Giữ trong MVP** (`MVP-08`, `MVP-09`, `MVP-10`) |
| **Snapshot `order_items` & cờ `is_active` (soft-delete)** | Khi Manager sửa giá/xóa món ở Phase 2 sẽ làm sai lịch sử hóa đơn và báo cáo doanh thu cũ. | **Giữ trong MVP** (`MVP-02`, `MVP-08`) |
| **RBAC & Chống IDOR theo `table_session_id`** | Lỗ hổng bảo mật nghiêm trọng: khách bàn A xem hoặc thanh toán đơn bàn B; nhân viên gọi nhầm API role khác. | **Giữ trong MVP** (`MVP-05`, `MVP-15`) |
| **URL QR dùng `table_token` ngẫu nhiên & giỏ hàng dùng `cart_item_id`** | Dùng `table_id` tuần tự dễ bị đoán URL chiếm khóa bàn khác; dùng `item_id` (như prototype) phải đập đi sửa lại API ở Phase 2. | **Giữ trong MVP** (`MVP-01`, `MVP-06`) |
| **Thu thập SĐT/Tên khách (UC01) gắn với job xóa 7 ngày (REQ-17/REQ-26)** | Nếu thu thập tên/SĐT ở MVP mà hoãn job tự xóa 7 ngày sẽ vi phạm Luật Bảo vệ Dữ liệu Cá nhân (Luật 91/2025/QH15). | **Hoãn cả 2 cùng nhau sang Phase 2** (vì bước nhập liên hệ là *optional* trong UC01). |

### 2.2. Phạm vi 3 giai đoạn
- **MVP (Thông luồng E2E & Demo được — 194 giờ)**:
  - Chốt API/HTMX contract, migration DB nền tảng, seed dữ liệu, deploy staging + logging + rollback.
  - Staff Login/Logout + RBAC (4 vai trò, Manager kế thừa Cashier).
  - Luồng chính đầy đủ: QR (`table_token`) + Table Lock (`SELECT FOR UPDATE` + *"Table in use"*) → Menu → Cart (`cart_item_id`) → Submit Order (idempotent transaction) → Kitchen Queue & Confirm → Payment (Non-cash stub + Cashier Confirm Cash) → Kitchen Prep (`Preparing`, `Ready`) → Gán Waiter & Confirm `Served` → Customer Status (HTMX polling 5s) → Cashier `Release table`.
  - Validate đầu vào cơ bản, chống IDOR, unit test & integration test luồng chính.
- **Phase 2 (Edge cases, luồng phụ & APScheduler thật)**:
  - APScheduler tiến trình riêng: `expireUnpaidOrders`, `releaseExpiredLocks` (2h), `retryWhenAvailable`, `purgeContactData` (7 ngày).
  - Form nhập tên/SĐT tùy chọn (UC01) + hiển thị chỉ cho Manager trong History Detail (UC12).
  - Kitchen Reject kèm lý do bắt buộc (UC07 A1) & cập nhật `Available / Sold Out` (UC09).
  - Waiter logout/deactivate trả task về `Unassigned` & phân công lại (UC10 A4).
  - Manager CRUD Menu & Category + upload/validate ảnh (UC13), Manager CRUD Staff Accounts + `invalidateAll` + chặn tự khóa Manager cuối cùng (UC14).
  - Lịch sử đơn hàng & lọc đầy đủ (UC12), Báo cáo bán hàng + Chart.js (UC15), xử lý nhiều đơn/1 phiên bàn.
- **Phase 3 (Tối ưu hiệu năng, Refactor & UX)**:
  - Shared `menuCache` (Redis/Memcached/DB cache) có invalidation tức thời + TTL 60s cho đa worker Gunicorn.
  - Load test theo NFR (50 bàn, 150 sessions, 300 req/phút, p95 < 2s) & tối ưu SQL/index.
  - Polish mobile/tablet UX, tối ưu low-bandwidth, backup DB tự động hàng đêm & monitoring uptime 99.5%.
  - Nâng cấp tùy chọn (Could have / Post-Release): WebSocket (Django Channels), báo cáo so sánh kỳ, thay `PaymentGatewayStub` bằng cổng thanh toán thật (VNPay/MoMo/VietQR).

---

## 3. Milestone MVP (Ưu tiên Walking Skeleton)

| Milestone | Mục tiêu & Điều kiện Demo / Kiểm thử | Các task hoàn thành | Thời điểm `[GIẢ ĐỊNH]` 12h/tuần |
|---|---|---|---|
| **M0 — Contract & Foundation** | Chốt API/HTMX contract, migration 14 bảng chạy sạch + rollback được, staging HTTPS + CI + logging hoạt động, seed dữ liệu mẫu. | `MVP-01` → `MVP-04` | Cuối Tuần 2 (Sprint 1) |
| **M1 — Walking Skeleton** | **Luồng chính chạy thông E2E** với logic tối thiểu từ điện thoại (quét QR → đặt món → Kitchen confirm → thanh toán stub/cash → prep → Waiter served → tracking) **deploy được lên môi trường staging**. | `MVP-05` → `MVP-12` | Cuối Tuần 4 (Sprint 2) |
| **M2 — MVP Demoable** | Đạt chuẩn khóa bàn (`SELECT FOR UPDATE` + *"Table in use"* + `Release table`), polling 5s, bảo mật RBAC/IDOR, unit + integration + concurrency test pass 100%, sẵn sàng demo nghiệm thu. | `MVP-13` → `MVP-17` | Cuối Tuần 5–6 (Sprint 3) |

---

## 4. Bảng Task MVP (Chia theo lát cắt dọc, tối đa 16h/task)

| ID | Module | Tên task | Mô tả | Loại | Ưu tiên | REQ liên quan | Phụ thuộc | Tiêu chí hoàn thành | Estimate (giờ) | Người phụ trách đề xuất |
|---|---|---|---|---|---|---|---|---|---|---|
| **MVP-01** | Core / Contract | Chốt API/HTMX Contract & Mock fixtures | Chốt danh sách URL, tham số (`table_token`, `cart_item_id`, mã `payments.method` chuẩn `CASH/EWALLET/BANK_CARD`), HTML fragment & mã lỗi để FE/BE làm song song. | BE | P0 | REQ-01..REQ-16 | — | Tài liệu contract được duyệt; có mock response cho FE ghép UI ngay. | 8 | Tech Lead |
| **MVP-02** | Core / DB | Migration DB nền tảng (mở rộng cho Phase 2) | Tạo Django models & initial migration cho 14 bảng (§4.3.2), đủ cột mở rộng (`request_id`, `payment_deadline`, `locked_by`, `is_active`, snapshot `order_items`), 9 indexes; sửa timeout 2h & bỏ `assigned_waiter_id` thừa. | DB | P0 | REQ-20, REQ-25 | MVP-01 | `migrate` & rollback migration chạy sạch trên MySQL 8.0; pass schema review. | 12 | Prog-1 (BE/DB) |
| **MVP-03** | Core / DevOps | Setup Staging, CI, Logging & Rollback | Dựng môi trường test (Nginx HTTPS + Gunicorn + MySQL 8), CI chạy lint/test, structured error/audit logging (che mật khẩu), tài liệu + script deploy & rollback (backup DB + revert release). | DevOps | P0 | REQ-21, REQ-24, REQ-27 | — | Staging truy cập qua HTTPS; test thành công 1 vòng deploy → rollback; log lỗi ghi đúng định dạng. | 12 | Tech Lead |
| **MVP-04** | Core / DB | Seed dữ liệu khởi tạo & tạo QR token | Viết management command `seed_demo` tạo 4 `roles`, 4 tài khoản mẫu (Manager, Kitchen, Cashier, Waiter), 10 bàn kèm `table_token` + QR PNG (`qrcode`), 3 danh mục & 10 món mẫu. | DB | P0 | REQ-01, REQ-02, REQ-15 | MVP-02 | Chạy lặp idempotent không lỗi; quét được mã QR mở đúng URL bàn. | 6 | Prog-1 (BE/DB) |
| **MVP-05** | Auth & RBAC | Đăng nhập/Đăng xuất nhân viên & RBAC | Triển khai `C_AuthController`, `staff_sessions`, hash mật khẩu PBKDF2/Argon2, decorator kiểm tra vai trò (Manager kế thừa Cashier, chặn truy cập chéo role). | BE | P0 | REQ-15, REQ-23, REQ-24 | MVP-02 | 4 vai trò login/logout đúng dashboard; role trái phép nhận 403; không lưu/log mật khẩu thuần. | 12 | Prog-2 (BE/HTMX) |
| **MVP-06** | Customer (Lát cắt 1) | Quét QR → Menu → Giỏ hàng (`cart_item_id`) | Luồng BE+HTMX: `C_SessionController` (tạo session & lock bàn cơ bản), `C_MenuController` (đọc menu active), `C_CartController` (thêm/sửa/xóa theo `cart_item_id`, validate `qty > 0`, chặn `Sold Out`). | BE | P0 | REQ-01, REQ-02, REQ-03 | MVP-01, MVP-02, MVP-04 | Khách mở link QR, xem menu, thao tác giỏ hàng và tính tổng tiền đúng trong DB. | 14 | Prog-2 (BE/HTMX) |
| **MVP-07** | Customer UI | Ghép giao diện Mobile Customer từ prototype | Chuyển đổi template Bootstrap 5 + HTMX từ `ui/templates/customer` (Menu, Item Detail, Cart, Payment, Status) nối vào API contract thật. | FE | P0 | REQ-01..REQ-07, REQ-22, REQ-27 | MVP-01 | Hiển thị chuẩn trên Chrome/Safari mobile; định dạng VND và badge trạng thái rõ ràng. | 14 | Prog-3 (FE/UI) |
| **MVP-08** | Order & Kitchen (Lát cắt 2) | Gửi đơn Idempotent → Kitchen Queue → Confirm | `C_OrderController.submitOrder` (1 transaction: recheck giá/còn hàng + `request_id` UNIQUE + snapshot `order_items` + xóa giỏ) & `C_ReviewController.confirmOrder` (atomic `Pending → Awaiting Payment`, set `payment_deadline`). | BE | P0 | REQ-04, REQ-08, REQ-25 | MVP-05, MVP-06 | Double-tap trả về đơn cũ không trùng; Kitchen thấy đơn FIFO và bấm Confirm thành công. | 14 | Prog-1 (BE/DB) |
| **MVP-09** | Payment (Lát cắt 3) | Payment Stub (Non-cash) & Cashier Confirm Cash | Tạo `PaymentGatewayAdapter` (stub non-cash trả `Success`), `C_PaymentController.pay` (1 order = 1 payment, đổi phương thức bằng `updateMethod`, lazy-check `now < deadline`), `confirmCashPayment` (atomic, lưu `confirmed_by_staff_id`). | BE | P0 | REQ-05, REQ-12, REQ-25 | MVP-08 | Non-cash stub chuyển `Paid` ngay; `Cash` hiện trên màn Cashier và xác nhận chuyển `Paid`; quá hạn bị chặn. | 14 | Prog-2 (BE/HTMX) |
| **MVP-10** | Prep, Serve & Track (Lát cắt 4) | Kitchen Prep → Gán Waiter → Served → Tracking | `C_PreparationController` (`Paid → Preparing → Ready`), tạo `service_events` & gán Waiter on-duty (`assignIfUnassigned`), `C_ServiceController.confirmServed` (`Ready → Served` 1 transaction), `C_TrackingController`. | BE | P0 | REQ-07, REQ-09, REQ-11, REQ-25 | MVP-09 | Thông trọn luồng `Paid → Preparing → Ready → Served`; khách xem đúng trạng thái đơn mình. | 14 | Prog-1 (BE/DB) |
| **MVP-11** | Staff UI | Ghép giao diện Staff (Login, Kitchen, Cashier, Waiter) | Chuyển đổi template từ `ui/templates/staff` nối vào contract thật cho Login, Kitchen Queue, Prep Board, Cashier Cash List, Waiter Task List. | FE | P0 | REQ-08, REQ-09, REQ-11, REQ-12, REQ-15, REQ-22 | MVP-01 | Responsive trên tablet/laptop; bấm thao tác cập nhật qua HTMX không lỗi JS. | 12 | Prog-3 (FE/UI) |
| **MVP-12** | QA / DevOps | Deploy Walking Skeleton & Smoke Test E2E **(M1)** | Deploy bản M1 lên staging, chạy smoke test E2E luồng chính trên điện thoại + laptop, xác nhận log lỗi hoạt động. | QA | P0 | REQ-01..REQ-12 | MVP-03, MVP-07, MVP-10, MVP-11 | Demo thông luồng E2E trên staging HTTPS; 0 lỗi 500; ghi nhận defect list (nếu có). | 8 | Analyst-1 (QA/BA) |
| **MVP-13** | Table Lock | Chống Race Lock bàn & Cashier `Release table` | Dùng `SELECT ... FOR UPDATE` trên `tables` khi tạo session; hiển thị màn hình *"Table in use"* cho thiết bị thứ 2; thêm nút `Release table` cho Cashier (cảnh báo nếu đơn chưa `Paid`). | BE | P0 | REQ-01, REQ-13, REQ-25 | MVP-06, MVP-08 | 2 điện thoại quét cùng lúc chỉ 1 giữ lock; Cashier nhả bàn xong khách mới đặt được ngay. | 10 | Prog-2 (BE/HTMX) |
| **MVP-14** | Real-time UX | HTMX Polling 5s (Status, Kitchen Queue, Waiter) | Gắn `hx-trigger="every 5s"` cho 3 màn hình lõi; tự dừng poll khi đơn ở trạng thái cuối; giữ trạng thái cũ + nút retry khi lỗi mạng. | FE | P1 | REQ-07, REQ-08, REQ-11, REQ-19 | MVP-07, MVP-10, MVP-11 | Tự cập nhật ≤ 5s không cần F5; dừng poll ở `Served`/`Rejected`/`Cancelled`. | 8 | Prog-3 (FE/UI) |
| **MVP-15** | Security | Hardening RBAC, chống IDOR & Validate đầu vào | Bắt buộc kiểm tra `order.table_session_id == cookie.session_id` trên mọi route khách, bật CSRF/HttpOnly/Secure cookie, validate `qty <= 20`, `notes <= 255`, `table_token`. | BE | P0 | REQ-23, REQ-24 | MVP-10, MVP-13 | Test tiêu cực IDOR/RBAC/input sai trả 403/400 và không rò dữ liệu. | 10 | Tech Lead |
| **MVP-16** | QA | Unit Test nghiệp vụ lõi & Transaction | Viết unit test tự động cho Order state machine, idempotency `request_id`, `cart_item_id`, `PaymentGatewayAdapter`, `assignIfUnassigned`, RBAC. | QA | P0 | REQ-01..REQ-12, REQ-25 | MVP-10, MVP-13 | Pass 100% trên CI; độ phủ code service/model lõi ≥ 80%. | 12 | Prog-1 (BE/DB) |
| **MVP-17** | QA | Integration Test E2E, Concurrency & UAT MVP **(M2)** | Chạy integration test luồng chính + test đồng thời (confirm/pay/lock cùng lúc), kiểm tra log/rollback, nghiệm thu bàn giao M2. | QA | P0 | REQ-01..REQ-15, REQ-19, REQ-23..REQ-27 | MVP-12, MVP-14, MVP-15, MVP-16 | 100% test case E2E & concurrency pass; ký nghiệm thu demo M2. | 14 | Analyst-2 (QA/BA) |

### Tổng Estimate & Đường găng (Critical Path) của MVP
- **Tổng estimate MVP:** **194 giờ** (17 tasks; mỗi task 6–14 giờ, không vượt ngưỡng 16 giờ).
- **Đường găng đến Walking Skeleton (M1):**  
  `MVP-01 (8h)` → `MVP-02 (12h)` → `MVP-04 (6h)` → `MVP-06 (14h)` → `MVP-08 (14h)` → `MVP-09 (14h)` → `MVP-10 (14h)` → `MVP-12 (8h)` = **90 giờ**.
- **Đường găng toàn MVP (đến M2):**  
  `MVP-01 (8h)` → `MVP-02 (12h)` → `MVP-04 (6h)` → `MVP-06 (14h)` → `MVP-08 (14h)` → `MVP-09 (14h)` → `MVP-10 (14h)` → `MVP-16 (12h)` → `MVP-17 (14h)` = **108 giờ**.
- **Phần làm song song được ngay từ ngày đầu:**
  - `MVP-03` (DevOps Staging/CI/Logging) chạy song song với `MVP-01`/`MVP-02`.
  - Sau khi xong `MVP-01` (8h), `MVP-07` & `MVP-11` (FE ghép UI theo contract) chạy song song hoàn toàn với nhánh BE (`MVP-02` → `MVP-10`).
  - `MVP-05` (Auth/RBAC) chạy song song với `MVP-04` + `MVP-06`.
  - `MVP-13`, `MVP-14`, `MVP-15` chạy song song sau khi nhánh BE lõi xong `MVP-08`/`MVP-10`.

---

## 5. Bảng Backlog Phase 2 và Phase 3

| ID | Phase | Hạng mục bị hoãn | REQ liên quan | Rủi ro khi chưa làm | Cách xử lý tạm trong MVP | Thời điểm cần làm |
|---|---|---|---|---|---|---|
| **BL-01** | Phase 2 | **APScheduler thật**: tự động hủy đơn quá hạn `T` (`expireUnpaidOrders`), tự mở khóa bàn idle 2h (`releaseExpiredLocks`), retry phân công Waiter (`retryWhenAvailable`) | REQ-06, REQ-11, REQ-13, REQ-19 | Đơn quá hạn không tự chuyển `Cancelled` trên màn hình nếu không có request chạm vào; bàn bị bỏ quên không tự giải phóng. | Kiểm tra điều kiện quá hạn (`now >= deadline`) ngay khi khách/Cashier bấm thanh toán (`lazy-check`); Cashier bấm `Release table` thủ công. | Sprint 4 (ngay sau M2) |
| **BL-02** | Phase 2 | **Kitchen Reject đơn kèm lý do** (UC07 A1) & hiển thị lý do trên Tracking | REQ-07, REQ-08 | Kitchen không thể từ chối đơn hết nguyên liệu trên hệ thống. | Chỉ demo nhánh Confirm trong MVP; hết món báo miệng tại quán trong bản demo M1/M2. | Sprint 4 |
| **BL-03** | Phase 2 | **Kitchen cập nhật `Available / Sold Out`** (UC09) | REQ-10 | Không tắt được món hết hàng trong ca làm việc. | Seed sẵn 1 món `is_available=False` để test chặn thêm vào giỏ trong MVP. | Sprint 4 |
| **BL-04** | Phase 2 | **Waiter logout/deactivate trả task về `Unassigned`** & phân công lại + hiển thị task `Unassigned` cho mọi Waiter login | REQ-11, REQ-15 | Nếu Waiter đột ngột nghỉ ca, đơn `Ready` bị treo trên tài khoản cũ. | MVP đảm bảo có sẵn Waiter on-duty trong kịch bản demo; xử lý reassignment ở Phase 2. | Sprint 4 |
| **BL-05** | Phase 2 | **Manager CRUD Menu & Category** + upload/validate ảnh món ăn (UC13) | REQ-14 | Quán không tự thêm/sửa/ẩn mềm món và danh mục qua web được. | Dùng dữ liệu menu từ `seed_demo` hoặc Django Admin trong MVP. | Sprint 5 |
| **BL-06** | Phase 2 | **Manager CRUD Staff Accounts** + `invalidateAll` session + chặn tự khóa Manager cuối cùng (UC14) | REQ-15 | Không quản lý tài khoản nhân viên trên UI; nhân viên bị tắt tài khoản không bị đá session ngay. | Dùng 4 tài khoản mẫu từ `seed_demo` trong MVP. | Sprint 5 |
| **BL-07** | Phase 2 | **Form nhập tên/SĐT tùy chọn (UC01) + Job tự xóa sau 7 ngày (`purgeContactData`) + hiển thị chỉ cho Manager (UC12)** | REQ-01, REQ-13, REQ-17, REQ-26 | Không có thông tin liên hệ khách khi cần xử lý khiếu nại. *(Hoãn cả 2 cùng lúc để tránh vi phạm Luật 91/2025/QH15)*. | Bỏ qua bước nhập liên hệ (vì là bước optional), vào thẳng Menu sau khi quét QR. | Sprint 5 |
| **BL-08** | Phase 2 | **Lịch sử đơn hàng & lọc đầy đủ (UC12)** + polling cho Cashier/Prep/History + xử lý nhiều đơn/1 phiên bàn | REQ-13, REQ-19 | Cashier/Manager chưa lọc được lịch sử theo khoảng ngày/trạng thái/phương thức. | MVP chỉ có danh sách đơn Cash đang chờ (`V_CashierPage`) và nút `Release table` cơ bản. | Sprint 5–6 |
| **BL-09** | Phase 2 | **Báo cáo bán hàng & Chart.js** (UC15 — doanh thu `Success`, số đơn theo trạng thái, top món bán chạy) | REQ-16 | Manager chưa có dashboard tổng hợp doanh thu/món bán chạy. | Kiểm tra doanh thu trực tiếp qua DB/Admin trong giai đoạn MVP. | Sprint 6 |
| **BL-10** | Phase 3 | **Shared `menuCache`** (Redis/Memcached/DB cache) có invalidation tức thời + TTL 60s cho đa worker Gunicorn | REQ-02, REQ-18 | Tải đọc menu cao dồn trực tiếp vào MySQL khi nhiều khách quét QR cùng lúc. | Query trực tiếp MySQL có index `menu_items(category_id, is_active)` trong MVP (đủ nhanh cho demo). | Sprint 6–7 |
| **BL-11** | Phase 3 | **Load Test & Tuning** (50 bàn, 150 sessions, 300 rpm, p95 < 2s), backup DB tự động hàng đêm, monitoring uptime 99.5% | REQ-18, REQ-20, REQ-21 | Chưa kiểm chứng chịu tải giờ cao điểm và khả năng phục hồi sự cố DB. | Backup thủ công trước mỗi đợt deploy staging trong MVP. | Sprint 7 |
| **BL-12** | Phase 3 | **Polish UI/UX mobile & low-bandwidth**, tối ưu asset, hoàn thiện tài liệu hướng dẫn người dùng | REQ-22, REQ-27 | Trải nghiệm trên mạng yếu hoặc màn hình nhỏ chưa tối ưu tối đa. | Dùng sẵn Bootstrap 5 + HTMX nhẹ từ prototype `ui/` trong MVP. | Sprint 7 |
| **BL-13** | Phase 3 / Post-Release | **Could-have & Thay Stub bằng tích hợp thật**: thay `PaymentGatewayStub` bằng VNPay/MoMo/VietQR thật; nâng cấp WebSocket (Django Channels); so sánh kỳ nâng cao | *(Could have / Out-of-scope §5.2)* | Không có thu tiền tự động ngoài thực tế; độ trễ polling 5s thay vì sub-second. | Dùng `PaymentGatewayStub` (mô phỏng non-cash) sau lớp `PaymentGatewayAdapter` & HTMX polling 5s. | Sau 14 tuần (hoặc cuối Sprint 7 nếu dư thời gian) |

---

## 6. Tóm tắt thay đổi so với kế hoạch cũ

*(So sánh với kế hoạch 7-sprint gốc trong §2.4.2 của `report/Group8_Final_Report.docx` — vốn đi tuần tự theo từng nhóm tính năng: Sprint 1 Thiết kế → Sprint 2 Menu/Cart → Sprint 3 Kitchen → Sprint 4 Payment → Sprint 5 Prep/Waiter → Sprint 6 Report → Sprint 7 Test/Deploy)*

| Hành động | Hạng mục cụ thể | Lý do thay đổi |
|---|---|---|
| **Giữ (và đẩy lên sớm)** | Schema DB 14 bảng mở rộng được, Auth & RBAC, Idempotency `request_id`, Transaction gửi đơn/thanh toán/phục vụ, Deploy staging & Logging. | Không thể hoãn vì ảnh hưởng trực tiếp đến toàn vẹn dữ liệu, bảo mật và tránh phải làm lại migration ở Phase 2. |
| **Tách (dọc hóa)** | Tách toàn bộ luồng đặt món–duyệt–thanh toán–chế biến–phục vụ–tracking (trước đây trải dài Sprint 2 → Sprint 5) thành **4 lát cắt dọc** (`MVP-06`, `MVP-08`, `MVP-09`, `MVP-10`) + **Walking Skeleton (M1)**. | Trước đây phải đợi đến cuối **Tuần 10 (Sprint 5)** mới thông được vòng đời đơn hàng; nay thông E2E và deploy staging ngay tại **M1 (Tuần 4)** để phát hiện lỗi tích hợp sớm. |
| **Tách (Contract & Mock)** | Tách riêng `MVP-01` (API/HTMX Contract) và `PaymentGatewayAdapter` (Stub) + `seed_demo` (`MVP-04`). | Cho phép FE (`MVP-07`, `MVP-11`) và BE (`MVP-05`→`MVP-10`) chạy song song ngay sau 8 giờ đầu, không phải chờ nhau. |
| **Hoãn sang Phase 2** | Manager CRUD Menu (`UC13`), Manager CRUD Staff (`UC14`), Kitchen Reject & Sold-out (`UC07 A1`, `UC09`), APScheduler jobs thật (`REQ-06`, `REQ-17`), Form nhập liên hệ khách (UC01), History filter (`UC12`), Sales Reports (`UC15`). | Không chặn việc chứng minh luồng cốt lõi E2E; dữ liệu mẫu được thay tạm bằng `seed_demo` và kiểm tra quá hạn bằng `lazy-check`. |
| **Hoãn sang Phase 3 / Bỏ khỏi MVP** | `menuCache` dùng shared cache, Load test 300 rpm, WebSocket (Django Channels), báo cáo so sánh kỳ; **bỏ** các route thừa của prototype (`reports/export/`, `cart/restore/`) và không lưu state in-memory trong Controller (`processedRequestIds`, `activeSessions`). | Loại bỏ độ phức tạp sớm và sửa lỗi kiến trúc không tương thích đa worker Gunicorn. |

---

## 7. Kiểm tra chéo độ phủ Yêu cầu (REQ-01 → REQ-27) & Khả thi Deadline

- **100% REQ (27/27)** đều đã có task (trong MVP hoặc Backlog Phase 2/3) và tiêu chí kiểm thử:
  - **Trong MVP**: `REQ-01` (core), `REQ-02` (core), `REQ-03`, `REQ-04`, `REQ-05`, `REQ-07`, `REQ-08` (Confirm), `REQ-09`, `REQ-11` (core), `REQ-12`, `REQ-13` (`Release table`), `REQ-15` (Auth/RBAC), `REQ-19` (polling 5s), `REQ-20` (indexes), `REQ-22` (core), `REQ-23`, `REQ-24`, `REQ-25`, `REQ-27` — kiểm thử qua `MVP-12` (Smoke E2E), `MVP-15` (Security), `MVP-16` (Unit test), `MVP-17` (Integration & Concurrency test).
  - **Hoàn thiện ở Phase 2**: `REQ-01` (contact form), `REQ-06`, `REQ-08` (Reject), `REQ-10`, `REQ-11` (retry/reassignment), `REQ-13` (history filter + 2h idle), `REQ-14`, `REQ-15` (Staff CRUD + `invalidateAll`), `REQ-16`, `REQ-17`, `REQ-19` (APScheduler ≤ 15s), `REQ-26`.
  - **Hoàn thiện ở Phase 3**: `REQ-02` (shared cache), `REQ-18` (load test 50 bàn / 150 sessions / 300 rpm), `REQ-20` (sub-second query tuning), `REQ-21` (backup tự động & uptime 99.5%), `REQ-22` (low-bandwidth polish).

**Đánh giá tính khả thi deadline (14 tuần):**
- Với `[GIẢ ĐỊNH]` team sinh viên làm ~12h/tuần/người: **MVP (~5–6 tuần) + Phase 2 (~6–7 tuần) + Phase 3 cốt lõi (~1–2 tuần) = ~13–14 tuần** → **khả thi cho toàn bộ Must have + Should have**, nhưng **không đủ thời gian cho Could have** (Django Channels WebSocket, so sánh kỳ nâng cao) — đề xuất **cắt/hoãn toàn bộ `BL-13`** ngay từ đầu để bảo vệ deadline.
