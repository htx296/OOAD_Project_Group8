# Giai đoạn 1: Phân tích Nghiệp vụ & Đối chiếu BA – SA

**Dự án:** QR Code-Based Dine-In Cafe Ordering System (OOAD Project – Group 8)  
**Nguồn tài liệu tham chiếu:**
- `report/Group8_Final_Report.docx`
- `report/notes/DECISIONS_R3.md`
- `report/diagrams/design/erd.py`, `report/diagrams/state/stm_order.py`, `report/diagrams/sequence/*.puml`
- `ui/` (Django 5.2 + Bootstrap 5 + HTMX prototype)

---

## 1. Tóm tắt nghiệp vụ và Phạm vi dự án

### 1.1. Tóm tắt nghiệp vụ
Hệ thống **QR Code-Based Dine-In Cafe Ordering System** là ứng dụng web cho phép khách hàng tại quán cà phê vừa và nhỏ tự đặt món bằng cách quét mã QR đặt trên bàn (không cần cài app, không cần đăng ký tài khoản), đồng thời kết nối quy trình vận hành giữa 5 nhóm người dùng:

- **Customer**: Quét QR bàn (cơ chế khóa bàn — *table lock* cho thiết bị đầu tiên), nhập tùy chọn tên/SĐT, xem menu, quản lý giỏ hàng, gửi đơn, thanh toán (tiền mặt hoặc không tiền mặt mô phỏng) và theo dõi trạng thái đơn.
- **Kitchen**: Duyệt đơn `Pending` theo hàng đợi FIFO (Confirm / Reject kèm lý do), cập nhật tiến độ chế biến (`Paid → Preparing → Ready`), và bật/tắt trạng thái còn hàng/hết hàng (`Available / Sold Out`).
- **Cashier**: Xác nhận thu tiền mặt tại quầy cho đơn `Awaiting Payment`, theo dõi toàn bộ lịch sử đơn hàng/giao dịch, và mở khóa bàn thủ công (`Release table`) sau khi khách thanh toán và rời đi.
- **Waiter**: Nhận đơn `Ready` được hệ thống tự động phân công (chọn Waiter đang *on-duty* có ít task mở nhất), mang ra bàn và xác nhận `Served`.
- **Manager** *(kế thừa toàn bộ quyền của Cashier)*: Quản lý thực đơn & danh mục, quản lý tài khoản & phân quyền nhân viên, xem thông tin liên hệ tùy chọn của khách trong chi tiết đơn, và xem báo cáo doanh thu/đơn hàng/món bán chạy.

**Vòng đời đơn hàng (Order Lifecycle):**
`Pending` → `Awaiting Payment` → `Paid` → `Preparing` → `Ready` → `Served`.  
Nhánh kết thúc thay thế: `Rejected` (từ `Pending`), `Cancelled` (từ `Awaiting Payment` khi quá hạn thanh toán `T = 10` phút, cấu hình 5–10 phút).

**Bối cảnh kỹ thuật & nguồn lực (§2.3, §2.4, §4.1):**
- **Stack**: Django 5.2 (Python), MySQL 8.0, Bootstrap 5.3, HTMX, APScheduler, Chart.js, Python `qrcode`; triển khai trên 1 VPS (Nginx + Gunicorn + tiến trình APScheduler riêng).
- **Đội ngũ & thời gian**: **8 thành viên** (1 PM, 1 Functional Lead, 2 Analysts, 1 Tech Lead, 3 Programmers), **14 tuần** (7 sprints × 2 tuần).

### 1.2. Phạm vi trong dự án (In-Scope — MoSCoW, §2.4.2 & `DECISIONS_R3.md`)
- **Must have**:
  - Xác thực nhân viên & phân quyền RBAC theo vai trò (Manager, Cashier, Kitchen, Waiter).
  - Quản lý thực đơn & danh mục (Manager), cập nhật còn hàng/hết hàng (Kitchen).
  - QR code theo bàn, khóa bàn theo phiên thiết bị, nhập thông tin liên hệ tùy chọn, menu số, giỏ hàng & gửi đơn (idempotent).
  - Hàng đợi Kitchen duyệt/từ chối đơn kèm lý do; cập nhật trạng thái chế biến (`Preparing`, `Ready`).
  - Ghi nhận phương thức thanh toán (`Cash`, `E-wallet (simulated)`, `Bank card (simulated)`) và Cashier xác nhận tiền mặt.
  - Theo dõi trạng thái đơn hàng cho Customer.
- **Should have**:
  - Tự động hủy đơn chưa thanh toán sau thời hạn `T` (APScheduler).
  - Tự động làm mới (HTMX polling 5s) trang theo dõi đơn hàng.
  - Tự động phân công Waiter cho đơn `Ready` và xác nhận `Served`.
  - Lịch sử đơn hàng/giao dịch & mở khóa bàn thủ công (`Release table`); báo cáo doanh thu, số lượng đơn theo trạng thái, món bán chạy.
- **Could have**:
  - Nâng cấp real-time push bằng WebSocket (Django Channels).
  - Biểu đồ nâng cao và so sánh kỳ trong báo cáo.

### 1.3. Phạm vi ngoài dự án (Out-of-Scope / Won't have — §1, §2.2.4, §2.4.2, §3.1, §5.2)
- Tích hợp cổng thanh toán thật (VNPay, MoMo, ZaloPay, VietQR) và quy trình hoàn tiền (refund).
- Quản lý bàn và tạo/sửa mã QR trên giao diện (dev/admin seed sẵn khi cài đặt).
- Quản lý tồn kho/nguyên liệu tự động.
- Đặt hàng online/giao hàng (delivery/takeaway), hỗ trợ đa chi nhánh.
- Ứng dụng mobile native, tài khoản khách hàng & chương trình tích điểm/loyalty.

---

## 2. Danh sách Yêu cầu Chức năng (FR) và Phi chức năng (NFR)

### 2.1. Yêu cầu Chức năng (Functional Requirements)

| Mã REQ | Mô tả yêu cầu | Độ ưu tiên | Nguồn tài liệu |
|---|---|---|---|
| **REQ-01** | **Khởi tạo phiên đặt món qua QR & Table Lock**: Xác thực `table_id` từ URL QR; thiết bị đầu tiên chiếm *table lock* (`locked_by`), thiết bị khác nhận thông báo *"Table in use – please order from the first phone or ask staff"*; cho phép nhập tùy chọn tên/SĐT (chỉ Manager thấy, tự xóa sau 7 ngày). | Must | §2.2.2, §3.1, UC01, `DECISIONS_R3.md` (R2-28, R2-29, R5) |
| **REQ-02** | **Xem thực đơn số**: Hiển thị danh sách danh mục và món đang active kèm giá, mô tả, trạng thái `Available / Sold Out`; lọc theo danh mục; xem chi tiết món; chặn thêm món đã `Sold Out`. Dùng menu cache (xóa cache ngay khi menu/availability đổi, TTL safety net 60s). | Must | §2.2.2, §3.1, UC02, `DECISIONS_R3.md` (R2-33) |
| **REQ-03** | **Quản lý giỏ hàng**: Thêm món kèm số lượng dương và ghi chú (`notes`); sửa số lượng/ghi chú hoặc xóa từng dòng giỏ hàng (`cart_item_id`); tự động tính lại tổng tiền; khóa nút gửi đơn khi giỏ trống. | Must | §2.2.2, UC03 |
| **REQ-04** | **Gửi đơn hàng (Idempotent)**: Kiểm tra lại phiên bàn, giỏ hàng, trạng thái còn hàng và giá hiện tại; tạo đơn `Pending` + lưu snapshot tên/giá món (`order_items`) + xóa giỏ hàng trong **1 DB transaction**; dùng `request_id` (UNIQUE) chống trùng đơn khi bấm lặp; đẩy vào hàng đợi Kitchen theo FIFO. | Must | §2.2.2, UC04 |
| **REQ-05** | **Thanh toán đơn hàng (Customer)**: Hiển thị tổng tiền, thời gian còn lại (`T = 10` phút sau Kitchen confirm, cấu hình 5–10 phút) và phương thức (`Cash`, `E-wallet (simulated)`, `Bank card (simulated)`). Non-cash mô phỏng thành công ngay (`Paid`); `Cash` giữ `Awaiting Payment` và hướng dẫn thanh toán tại quầy. Đổi phương thức cập nhật bản ghi `payments` hiện có (1 order = 1 payment). Chặn truy cập chéo phiên bàn. | Must | §2.2.2, §3.1, UC05 |
| **REQ-06** | **Tự động hủy đơn quá hạn thanh toán**: Job chạy nền (APScheduler) kiểm tra đơn `Awaiting Payment` có `now >= payment_deadline` (kể cả đơn chọn `Cash` chưa được Cashier xác nhận), cập nhật nguyên tử sang `Cancelled`, hủy `Payment` đang `Pending`, và ghi thông báo cho khách. | Should | §2.2.2, §3.1, UC05 (A3), Fig. 3.12b |
| **REQ-07** | **Theo dõi trạng thái đơn hàng**: Khách xem trạng thái đơn thuộc đúng phiên bàn của mình, lý do từ chối (`Rejected`) hoặc trạng thái hủy (`Cancelled`); tự động làm mới mỗi 5 giây (HTMX polling) và dừng khi đơn ở trạng thái cuối (`Served`, `Rejected`, `Cancelled`); giữ trạng thái cũ và cho phép retry khi mất kết nối. | Must (tracking) / Should (auto-refresh) | §2.2.2, §3.1, UC06, `DECISIONS_R3.md` (R2-34) |
| **REQ-08** | **Duyệt đơn hàng tại Kitchen**: Hiển thị hàng đợi đơn `Pending` theo FIFO (polling 5s); xem chi tiết bàn, món, số lượng, ghi chú; Confirm (chuyển nguyên tử `Pending → Awaiting Payment`, khởi tạo `payment_deadline`, thông báo khách) hoặc Reject (bắt buộc có lý do, chuyển `Rejected`, thông báo khách). | Must | §2.2.2, UC07 |
| **REQ-09** | **Cập nhật tiến độ chế biến tại Kitchen**: Hiển thị bảng chế biến gồm đơn `Paid` và `Preparing`; chuyển trạng thái hợp lệ `Paid → Preparing → Ready` (chặn đơn chưa thanh toán/đã hủy); khi chuyển `Ready`, kích hoạt tự động phân công Waiter. | Must | §2.2.2, UC08, `DECISIONS_R3.md` (R2-34) |
| **REQ-10** | **Cập nhật trạng thái còn/hết món tại Kitchen**: Xem danh sách món active theo danh mục (chỉ đọc thông tin món), bật/tắt `Available / Sold Out` và xóa `menuCache` ngay lập tức; không tự xóa món đang nằm trong giỏ hoặc đơn `Pending`. | Must | §2.2.2, UC09 |
| **REQ-11** | **Phân công Waiter tự động & Xác nhận phục vụ**: Khi đơn `Ready`, tạo `ServiceEvent` (`Unassigned`) và gán tự động cho Waiter *on-duty* (`is_active` và đang có session đăng nhập hợp lệ) có ít task mở nhất bằng conditional update (`WHERE waiter_id IS NULL`); nếu không có ai on-duty thì giữ `Unassigned` và retry định kỳ/khi có Waiter login; màn hình Waiter poll mỗi 5s hiển thị task của mình + task `Unassigned`; chỉ Waiter được gán mới xác nhận `Served` (`served_at` + `status = Served` trong 1 transaction); khi Waiter logout hoặc bị deactivate, trả task mở về `Unassigned` để phân công lại. | Should | §2.2.2, §3.1, UC10, `DECISIONS_R3.md` (R2-11, R2-31, R2-37) |
| **REQ-12** | **Xác nhận thanh toán tiền mặt (Cashier/Manager)**: Hiển thị danh sách đơn `Awaiting Payment` chọn `Cash` kèm đồng hồ đếm ngược; tìm kiếm theo mã đơn; xác nhận thu tiền (kiểm tra nguyên tử còn `Awaiting Payment` và `now < deadline`), ghi `confirmed_by_staff_id`, `paid_at`, chuyển `Paid`, cho phép Kitchen chế biến; xử lý idempotent khi bấm xác nhận lặp. | Must | §2.2.2, UC11 |
| **REQ-13** | **Theo dõi đơn hàng, tra cứu lịch sử & Mở khóa bàn (Cashier/Manager)**: Xem danh sách đơn hôm nay; lọc toàn bộ lịch sử (không giới hạn phạm vi ngày/bàn) theo khoảng ngày, mã đơn, bàn, trạng thái, phương thức thanh toán; xem chi tiết đơn & thanh toán (thông tin liên hệ khách chỉ hiển thị cho Manager); thực hiện **Release table** thủ công (cảnh báo xác nhận nếu đơn mới nhất chưa `Paid`); job nền tự động mở khóa bàn sau 2 giờ không hoạt động (safety net). | Should | §2.2.2, §3.1, UC12, `DECISIONS_R3.md` (R2-23, R5) |
| **REQ-14** | **Quản lý thực đơn & danh mục (Manager)**: Thêm, sửa, xóa/ẩn mềm món ăn (kiểm tra tên, giá > 0, danh mục tồn tại, ảnh hợp lệ; nếu món đã được tham chiếu trong `order_items`/`cart_items` thì chỉ soft-deactivate); thêm, sửa, bật/tắt danh mục (tên duy nhất); xóa `menuCache` sau mỗi lần lưu. | Must | §2.2.2, UC13 |
| **REQ-15** | **Xác thực & Quản lý tài khoản nhân viên (Manager)**: Đăng nhập/đăng xuất nhân viên theo session server-side, điều hướng dashboard theo vai trò; Manager tạo/cập nhật/đổi vai trò/deactivate tài khoản (`username` duy nhất, mật khẩu băm, cập nhật không bắt buộc nhập lại mật khẩu); khi deactivate hoặc đổi vai trò thì hủy ngay mọi session đang mở của tài khoản đó (`invalidateAll`) và phân công lại task nếu là Waiter. | Must | §2.2.2, §3.1, UC14, §4.2.3.1 |
| **REQ-16** | **Báo cáo bán hàng (Manager)**: Chọn khoảng ngày (`start <= end`), tổng hợp theo `orders.created_at`: tổng doanh thu và doanh thu theo ngày (chỉ tính `payments.status = Success`), số lượng đơn theo từng trạng thái, top món bán chạy theo số lượng; hiển thị KPI cards, bảng và biểu đồ Chart.js; xử lý trường hợp không có dữ liệu. | Should | §2.2.2, §3.1, UC15, `DECISIONS_R3.md` (R2-32) |
| **REQ-17** | **Tự động xóa dữ liệu liên hệ khách hàng**: Job nền (APScheduler) tự động xóa/ẩn danh `contact_name`, `contact_phone`, `contact_saved_at` sau 7 ngày. | Must (Legal) | §2.3.4, §3.1, §3.5, §4.2.1.5, §4.2.3.2 |

### 2.2. Yêu cầu Phi chức năng (Non-Functional Requirements)

| Mã REQ | Nhóm | Mô tả yêu cầu | Nguồn tài liệu |
|---|---|---|---|
| **REQ-18** | Performance | Chịu tải **50 bàn**, **150 concurrent customer sessions**, đỉnh **300 requests/phút**; **95% request phản hồi < 2 giây**. | §3.5, `DECISIONS_R3.md` (R2-35) |
| **REQ-19** | Performance (Polling & Jobs) | HTMX polling mỗi **5 giây** cho Customer order status, Kitchen queue, Waiter task list; APScheduler xử lý đơn quá hạn và phân công Waiter trong vòng **15 giây** kể từ khi đến hạn. | §3.5, §4.1.1 |
| **REQ-20** | Performance (DB) | Truy vấn lịch sử (UC12) và báo cáo tổng hợp (UC15) dưới 1 giây nhờ bộ DB indexes quy định. | §3.5, §4.3.2 |
| **REQ-21** | Operational | Uptime tối thiểu **99.5%** trong giờ hoạt động quán; bảo trì định kỳ và backup DB tự động hàng đêm. | §3.5 |
| **REQ-22** | Compatibility & Resilience | Hoạt động trên trình duyệt mobile (Chrome, Safari, Firefox) không cần cài app; dashboard nhân viên responsive trên tablet/laptop (Bootstrap 5); payload nhẹ chịu được Wi-Fi/4G yếu. | §2.2.4, §2.3.1, §3.5 |
| **REQ-23** | Security (RBAC & Isolation) | Kiểm soát RBAC chặt ở cả View và Controller; khách hàng chỉ truy cập giỏ hàng và đơn hàng thuộc đúng `table_session_id` (cookie server-side), không rò rỉ dữ liệu đơn khác. | §3.5, §4.2.3 |
| **REQ-24** | Security (Auth & Web) | Mật khẩu băm bằng Django PBKDF2/Argon2 (không lưu/log plaintext); toàn bộ traffic chạy HTTPS (TLS); bật bảo vệ CSRF, XSS, SQL Injection, session hijacking. | §2.3.1, §3.5 |
| **REQ-25** | Transactional Integrity | Idempotency cho gửi đơn (`UNIQUE request_id`); chuyển trạng thái đơn/thanh toán/phân công Waiter dùng conditional update nguyên tử (`UPDATE ... WHERE ...`). | §3.4, §3.5 |
| **REQ-26** | Legal & Privacy | Tuân thủ Luật Bảo vệ Dữ liệu Cá nhân Việt Nam (Luật số 91/2025/QH15 & Nghị định 356/2025/ND-CP) cho tên/SĐT khách; tuân thủ giấy phép mã nguồn mở (Django, MySQL, Bootstrap, HTMX, APScheduler, Chart.js, qrcode). | §2.3.4, §3.5 |
| **REQ-27** | Usability & Maintainability | Giao diện dễ dùng ít cần đào tạo, badge trạng thái rõ ràng, định dạng tiền tệ VND; mã nguồn tập trung trong 1 Django project dễ bảo trì. | §2.3.2, §3.5 |

---

## 3. Đối chiếu BA với SA

### 3.1. Chỗ mâu thuẫn (Inconsistencies / Conflicts)

| # | Hạng mục | Mô tả phía BA (Chương 2, 3, `DECISIONS_R3.md`) | Mô tả phía SA (Chương 4, `erd.py`, `ui/`) | Tác động |
|---|---|---|---|---|
| 1 | **Timeout khóa bàn (`last_activity`)** | §3.1, UC01 A3, UC12 A6, `DECISIONS_R3.md` (R5): **2 giờ (120 phút)** không hoạt động. | §4.3.2 bảng `table_sessions` cột 9 (`last_activity`): ghi **15 phút** (sót từ R2-28), trong khi §4.2.3.2 và footer §4.3.2 ghi 2 giờ. | Dễ implement sai timeout nếu dev đọc trực tiếp bảng schema. |
| 2 | **Cột `assigned_waiter_id` trên bảng `orders`** | §3.1, UC10: phân công lưu qua `ServiceEvent`. | §4.3.1 bảng tóm tắt (dòng 10 `orders`) ghi lưu *"assigned waiter"*, và `erd.py` dòng 78 còn config `('orders','assigned_waiter_id')`; nhưng §4.3.2 bảng `orders` chi tiết **không có** cột này và `service_events.waiter_id` khẳng định là nơi duy nhất lưu phân công. | Nhầm lẫn khi viết migration DB. |
| 3 | **Mốc tính 7 ngày xóa dữ liệu liên hệ khách** | §2.3.4, §3.5, `DECISIONS_R3.md` (R2-29), §4.1.1: **7 ngày sau khi đặt đơn** (*after the order*). | §3.1, §4.2.1.5 (`contact_saved_at`), §4.3.2: **7 ngày sau khi lưu thông tin** (*after `contact_saved_at`*). | Hành vi job xóa khác nhau nếu khách nhập SĐT nhưng không đặt đơn. |
| 4 | **Định danh dòng giỏ hàng khi sửa/xóa** | UC03 step 4 & §4.2.1.8, §4.2.3.4: dùng **`cart_item_id`**. | UI prototype (`ui/ordering/urls.py`): dùng **`item_id`** (`cart/update/<int:item_id>/`, `cart/remove/<int:item_id>/`). | Không hỗ trợ cùng 1 món có 2 ghi chú khác nhau nếu giữ route của prototype. |
| 5 | **Giá trị `payments.method`** | §4.2.1.13 `M_Payment.method`: `Cash`, `E-wallet`, `Bank card`. | §4.3.2 bảng `payments`: `Cash`, `E-wallet (Simulated)`, `Bank card (Simulated)`. | Lệch enum/filter giữa backend, DB và màn hình History (UC12). |
| 6 | **Danh sách Index & tên bảng** | §3.5 NFR liệt kê 8 index, viết sai tên bảng `sessions(staff_id)` và thiếu `table_sessions(table_id, is_active)`. | §4.3.2 liệt kê 9 index với tên đúng `staff_sessions(staff_id)` và bổ sung `table_sessions(table_id, is_active)`. | Sai lệch checklist kiểm thử hiệu năng & migration. |
| 7 | **Quản lý tài khoản nhân viên (UC14 vs UI Prototype)** | UC14 step 4: Tạo mới và cập nhật đầy đủ (`username`, `full_name`, `role`, `is_active`, `password`). | `ui/management/urls.py`: chỉ có route đổi role, đổi password, toggle active — **thiếu** tạo tài khoản mới và sửa `full_name`/`username`. | UI prototype chưa phủ đủ UC14. |

### 3.2. Yêu cầu BA chưa có thiết kế đầy đủ ở SA
1. **Upload và kiểm tra file ảnh món ăn (UC13 S1/S2, A1)**: `C_MenuController.validateItem()` (§4.2.3.3) chỉ kiểm tra `name`, `price > 0`, `category exists`; chưa thiết kế lưu trữ file media (`MEDIA_ROOT` / giới hạn dung lượng / định dạng file).
2. **Cấu hình thời hạn thanh toán `T` (5–10 phút)**: Chưa có bảng cấu hình hay giao diện cấu hình (chỉ là thuộc tính `C_ReviewController.paymentWindowMinutes`).
3. **Thông báo thanh toán thành công (UC05 step 5, UC11 step 7)**: `M_Notification` không có method thông báo thanh toán thành công và `C_PaymentController` không gọi `M_Notification`.
4. **Cơ chế hiển thị `M_Notification`**: Có bảng `notifications` nhưng không có Controller/View nào đọc bảng này hay gọi `markAsRead()`.
5. **Route `logout/` trên UI**: `C_AuthController.logout()` được thiết kế nhưng `ui/staff/urls.py` chưa có route `logout/`.
6. **Chuyển đổi `tables.status`**: Không có luồng hay method nào cập nhật `tables.status` (`Available` ↔ `Occupied`).
7. **Polling cho Cashier, Kitchen Prep & History (UC08, UC11, UC12)**: Chưa quy định tần suất polling ngoài 3 màn hình lõi (Customer status, Kitchen queue, Waiter tasks).

### 3.3. Thiết kế ở SA không gắn với yêu cầu nào / không tương thích kiến trúc
1. **Bảng `notifications` (đặc biệt `recipient_type` của staff & `is_read`)**: Không có yêu cầu hộp thư thông báo (inbox) trong BA.
2. **State lưu in-memory trong Controller/Service**: `C_OrderController.processedRequestIds`, `C_SessionController.activeSessions`, `C_ServiceController.activeTasks`, `M_KitchenQueue.enqueue()/remove()`, `C_MenuController.menuCache` cục bộ — **mất đồng bộ khi Gunicorn chạy đa worker process** (§4.1.1).
3. **`M_Table.generateQRCode()`**: Quản lý bàn/QR là out-of-scope, chỉ nên là CLI seed script.
4. **`M_Role.getPermissions()`**: Không có bảng permissions hay yêu cầu phân quyền động.
5. **Route dư trong UI Prototype**: `reports/export/` và `cart/restore/` không có trong BA/SA.

---

## 4. Điểm mơ hồ và Trường hợp chưa được mô tả

1. **Xử lý lỗi (Error Handling)**:
   - Đặt nhiều đơn liên tiếp trong cùng 1 `table_session` (UC06 hiển thị 1 đơn hay nhiều đơn? UC12 A5 kiểm tra đơn mới nhất hay tất cả đơn chưa kết thúc?).
   - Khách đổi từ `Cash` sang `E-wallet` đúng lúc Cashier bấm `Confirm Cash Received`.
   - Quy tắc validation cụ thể cho `contact_phone`, `notes`, `rejection_reason`, `maxItemQuantity`, độ mạnh mật khẩu nhân viên.
   - Cơ chế giám sát/khôi phục tiến trình APScheduler khi crash.
2. **Phân quyền & Bảo mật (Authorization & Session)**:
   - Chưa chặn Manager tự deactivate mình hoặc hạ quyền Manager cuối cùng.
   - Cơ chế lưu `deviceToken` (cookie vs `localStorage`) và rủi ro tự khóa mình khi dùng ẩn danh/webview.
   - Hành vi khi khách mở lại UC05/UC06 sau khi Cashier đã `Release table` hoặc hết 2h idle.
   - Giá trị `staff_sessions.expires_at` (`sessionTimeout`) và trường hợp Waiter đóng trình duyệt không Logout (vẫn bị gán đơn `Ready`).
3. **Dữ liệu cũ & Vòng đời dữ liệu**:
   - Khi Manager deactivate `category`, hành vi với `menu_items` thuộc danh mục đó và các dòng đang nằm trong `cart_items`.
   - UC15 `top_selling_items` có lọc bỏ đơn `Rejected`/`Cancelled`/`Pending` không?
   - Timezone (`Asia/Ho_Chi_Minh`, UTC+7) khi nhóm báo cáo theo ngày & `findToday()`.
   - Danh sách dữ liệu seed ban đầu tối thiểu.
4. **Đồng thời (Concurrency)**:
   - Race khi 2 điện thoại cùng quét QR 1 bàn trống đồng thời (cần `SELECT ... FOR UPDATE` trên `tables`).
   - Race giữa Confirm Cash và APScheduler `expireUnpaidOrders()`, giữa `assignIfUnassigned` và Waiter logout/deactivate.
   - Race khi Manager sửa giá món đúng lúc khách bấm Submit Order.
5. **Tích hợp & Triển khai**:
   - Shared cache backend cho `menuCache` trên đa worker Gunicorn.
   - Dùng Django `AbstractBaseUser` + Session framework chuẩn hay tự viết auth middleware theo bảng `staff_accounts`/`staff_sessions`.
   - Định dạng URL QR (`/t/<table_token>/` ngẫu nhiên thay vì `/t/<table_id>/` tuần tự).

---

## 5. Danh sách Câu hỏi cho BA / SA

### A. Chặn triển khai (Blocker)
1. **Năng lực team & Deadline (PM/BA)**: Số giờ làm việc/tuần của từng thành viên trong team 8 người (part-time sinh viên hay full-time)? Analysts/PM có tham gia code/QA không?
2. **Table lock timeout (BA/SA)**: Xác nhận chốt **2 giờ (120 phút)** và sửa mô tả `15 minutes` còn sót ở bảng `table_sessions` (§4.3.2)?
3. **Cơ chế QR URL (SA)**: Dùng `table_token` ngẫu nhiên (`/t/<table_token>/`) thay cho `table_id` tuần tự để chống chiếm khóa bàn khác?
4. **Nhiều đơn trong 1 phiên bàn (BA)**: Cho phép đặt nhiều đơn trong 1 phiên bàn không? Cách hiển thị ở UC06 và điều kiện cảnh báo ở `Release table` (UC12 A5)?
5. **Kiến trúc Auth & Cache (SA)**: Dùng `AbstractBaseUser` + Django Session chuẩn hay custom? Bỏ in-memory state ở Controller/Service để tương thích đa worker Gunicorn?
6. **Bảng `notifications` (BA/SA)**: Có giữ bảng `notifications` và thêm UI đọc thông báo ở UC06, hay lược bỏ vì đã polling trạng thái đơn trực tiếp?

### B. Nên làm rõ (Should Clarify)
7. `top_selling_items` (UC15) chỉ tính đơn đã thanh toán thành công (`Paid`→`Served`) hay tất cả đơn không bị `Rejected`/`Cancelled`?
8. Mốc xóa 7 ngày tính từ `contact_saved_at` hay `orders.created_at`?
9. Giá trị `sessionTimeout` của nhân viên và cơ chế xử lý Waiter quên Logout?
10. Thời hạn thanh toán `T` (5–10 phút) cấu hình qua `.env` hay giao diện Manager?
11. Lưu ảnh món ăn trên ổ đĩa VPS (`MEDIA_ROOT` qua Nginx), giới hạn kích thước & định dạng nào?
12. Bỏ `reports/export/` & `cart/restore/` khỏi phạm vi; sửa cart dùng `cart_item_id` và bổ sung tạo/sửa tài khoản nhân viên theo UC14?
13. Áp dụng HTMX polling 5s cho Cashier, Kitchen Prep và History live view?

### C. Có thể giả định (Can Assume — `[GIẢ ĐỊNH]`)
14. `[GIẢ ĐỊNH]` Chuẩn hóa `payments.method` trong DB: `CASH`, `EWALLET`, `BANK_CARD`.
15. `[GIẢ ĐỊNH]` Không thêm `orders.assigned_waiter_id` (chỉ dùng `service_events.waiter_id`); `tables.status` chỉ quản trị `Available / Inactive`.
16. `[GIẢ ĐỊNH]` Chặn Manager tự deactivate chính mình hoặc hạ quyền/deactivate Manager active cuối cùng.
17. `[GIẢ ĐỊNH]` Timezone chuẩn `Asia/Ho_Chi_Minh` (UTC+7); `maxItemQuantity = 20`; `notes <= 255` ký tự; mật khẩu nhân viên >= 8 ký tự; `contact_phone` 9–11 chữ số.
18. `[GIẢ ĐỊNH]` Deactivate `category` ẩn toàn bộ món thuộc danh mục đó và chặn khi submit đơn.
19. `[GIẢ ĐỊNH]` Ưu tiên hoàn thiện toàn bộ **Must have + Should have** trong 14 tuần; hoãn/cắt **Could have** (Django Channels, so sánh kỳ nâng cao) để bảo vệ deadline.
