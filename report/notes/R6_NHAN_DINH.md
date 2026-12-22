# Nhận định cho 50 phát hiện của vòng review R6

Chi tiết và trích dẫn slide của từng mục nằm trong `R6_REVIEW.md`. Số trang theo bản 139 trang.
Mục có dấu (✓) là mình đã tự mở hình hoặc văn bản để đối chiếu và xác nhận đúng; các mục còn lại dựa trên kết quả của reviewer.

Tổng: **sửa 45, bỏ qua 4, chuyển cho người 1**.

## Critical

| Mã | Lỗi | Nhận định | Cách làm |
|---|---|---|---|
| C01 ✓ | "Release table" chỉ gỡ khóa, phiên cũ vẫn còn. Khách sau quét mã sẽ vào lại phiên của khách trước, thấy giỏ và đơn cũ | **Sửa** | Nhả bàn (bằng tay hoặc sau 2 tiếng) thì kết thúc luôn phiên: gọi `endSession()`. Fig 3.8, 3.19a, UC01, UC12, bảng class |
| C02 | Fig 3.19a: thu ngân bấm hủy mà bàn vẫn bị nhả; không có bước tra đơn của bàn | **Sửa** | Vẽ lại đoạn Release table, có nhánh xác nhận / hủy / bàn đã nhả |
| C03 ✓ | Fig 3.12a: mở trang thanh toán không kiểm tra phiên, trong khi bảng class đã ghi có | **Sửa** | Thêm `sessionId` và nhánh từ chối; thu ngân dùng thao tác tra cứu riêng ở Fig 3.18 |

## Major

| Mã | Lỗi | Nhận định | Cách làm |
|---|---|---|---|
| M01 ✓ | Bảng `table_sessions` (tr. 115) còn ghi "15 minutes" | **Sửa** | Sửa chữ |
| M02 | Thanh toán và hủy quá hạn có thể xảy ra cùng lúc: tiền ghi Success nhưng đơn đã Cancelled | **Sửa** | Đổi đơn sang Paid trước, thất bại thì trả trạng thái hiện tại; ghi chú "one transaction" ở Fig 3.12a, 3.18 |
| M03 | Fig 3.17b kiểm tra đúng phục vụ nhưng không tải ServiceEvent | **Sửa** | Thêm 1 message `findByOrder` |
| M04 | Fig 3.17a: thử phân việc lại sẽ tạo trùng ServiceEvent | **Sửa** | Thêm `opt [no service event yet]` và 2 thao tác vào bảng class |
| M05 | Sửa/xóa món trong giỏ không kiểm tra phiên | **Sửa** | Thêm `sessionId`, cùng bản chất với C02 vòng trước |
| M06 | Không có thao tác tìm/tạo giỏ của phiên; dòng giỏ thiếu đơn giá | **Sửa** | Thêm `findOrCreateBySession`, thêm `cartId`, `unitPrice` |
| M07 | Fig 3.13: vòng tự làm mới không kiểm tra lại phiên | **Sửa** | Dùng `refreshStatus(orderId, sessionId)` trong vòng lặp |
| M08 | Danh sách đơn của bếp không có thao tác nào tải về | **Sửa** | Thêm 1 thao tác cho mỗi màn ở Fig 3.14, 3.15 |
| M09 ✓ | Fig 4.1b còn quan hệ cũ, câu ở tr. 61 sai | **Sửa** | Vẽ lại từ script, sửa câu |
| M10 ✓ | Fig 4.4a còn `validateNameAndPrice()` và chữ ký cũ | **Sửa** | Vẽ lại từ script |
| M11 | Thông tin liên hệ chỉ Manager xem được nhưng không có trong Fig 3.19b | **Sửa** | Thêm `opt [user is Manager]` |
| M12 | Không chỗ nào cập nhật `last_activity`, nên sau 2 tiếng bàn bị nhả dù khách vẫn đang dùng | **Sửa (chữ)** | 1 thao tác `touch()` và 1 câu, không thêm vào từng sequence |
| M13 | Hai điện thoại quét cùng lúc có thể tạo hai phiên | **Sửa (gọn)** | 1 ghi chú ở Fig 3.8: khóa dòng của bàn trong một transaction |
| M14 | Fig 3.2 thiếu nhánh "Table in use" | **Sửa** | Thêm 1 decision |
| M15 | Danh mục/món đã ẩn không tải lại được để bật lại | **Sửa (chữ)** | Màn Manager tải cả mục đã ẩn |
| M16 | Cache và danh sách request nằm trong bộ nhớ từng worker | **Sửa (chữ)** | 1 câu "cache dùng chung"; bỏ `processedRequestIds` vì DB đã có UNIQUE |
| M17 | Fig 4.10a thiếu bộ lọc bàn; vài bàn đang khóa không có nút nhả | **Sửa** | Sửa UI, chụp lại |
| M18 | "Đơn chưa Paid" hiểu sát chữ thì đơn Served cũng bị cảnh báo | **Sửa (chữ)** | Thống nhất: không hỏi khi mọi đơn đã thanh toán, bị từ chối hoặc đã hủy |
| M19 | Thông báo không ghi đơn nào | **Sửa** | Thêm `orderId` vào 2 thao tác |

## Minor

| Mã | Lỗi | Nhận định | Cách làm |
|---|---|---|---|
| m01 | Fig 4.2 thiếu quan hệ Table–Order, SalesReport–Order | **Sửa** | Fig 4.2 đằng nào cũng vẽ lại |
| m02 | `showStatus()`, `confirm()` không có trong bảng class | **Sửa** | Bỏ message thừa |
| m03 | Message hiển thị lệch tham số với bảng class | **Sửa (chữ)** | Mở rộng câu quy ước, chỉ sửa 3 chỗ sai thật |
| m04 | Fig 3.12a: điều kiện các nhánh chồng nhau | **Sửa** | Làm cùng C03 |
| m05 | Fig 3.4 thiếu bước kiểm tra còn hạn trước khi ghi tiền mặt | **Bỏ qua** | Sequence đã có. Thêm 1 câu: activity diagram vẽ luồng chính, ngoại lệ nằm ở đặc tả UC |
| m06 | Fig 3.5 thiếu nhánh lỗi | **Bỏ qua** | Như m05 |
| m07 | Fig 3.6 thiếu nhánh bật/tắt danh mục | **Bỏ qua** | Như m05 |
| m08 | Kiểm tra ảnh, tên trùng chưa có thao tác; nhãn A1 phải là A3 | **Sửa** | Sửa mô tả, đổi nhãn Fig 3.20a |
| m09 | Đổi vai trò phục vụ thì việc đang mở không được giao lại | **Chuyển cho người** | 1 câu ở UC14: Manager kiểm tra phục vụ không còn việc mở rồi mới đổi vai trò. Không vẽ lại |
| m10 ✓ | Mô tả bảng orders còn "assigned waiter" | **Sửa (chữ)** | Xóa cụm này |
| m11 ✓ | "7 days after the order" lệch với "after they were saved" | **Sửa (chữ)** | Thống nhất "after they were saved" |
| m12 | §3.5 liệt kê 8 chỉ mục, §4.3 có 9 | **Sửa (chữ)** | §3.5 dẫn sang §4.3 |
| m13 ✓ | "Confirmed" không phải trạng thái đơn | **Sửa (chữ)** | Đổi thành Awaiting Payment |
| m14 | Kiểu dữ liệu lệch (String/Boolean, role/roleId) | **Sửa (chữ)** | Thống nhất kiểu |
| m15 | `setStatus` không ghi trạng thái mong đợi | **Sửa (chữ)** | Ghi vào mô tả, giữ chữ ký |
| m16 | Fig 4.13: điều kiện chồng nhau, thiếu đường quay lại | **Sửa** | Vẽ lại từ script |
| m17 | Fig 4.14: nhãn và đường quay lại | **Bỏ qua** | Hình vẫn đọc được, thêm mũi tên sẽ rối |
| m18 | Fig 4.12 có Export CSV không thuộc UC nào; thiếu số đơn theo trạng thái | **Sửa** | Bỏ nút, thêm bảng nhỏ, chụp lại |
| m19 | Màn tài khoản chỉ có "Edit Role" | **Sửa** | Đổi nhãn thành "Edit", chụp lại |
| m20 | Màn phục vụ không phân biệt việc chưa ai nhận | **Sửa (chữ)** | 1 câu ở §4.4.2.11 |
| m21 | Danh sách màn hình polling 5 giây chưa đủ | **Sửa (chữ)** | Bổ sung |
| m22 | Ai đổi tình trạng món được nói hai kiểu | **Sửa (chữ)** | 1 câu |
| m23 | Doanh thu theo kỳ dễ hiểu là theo ngày trả tiền | **Sửa (chữ)** | Sửa mô tả thành theo `created_at` |
| m24 | Fig 4.1c thiếu 1 job, nhãn WSGI sai chỗ | **Sửa** | Vẽ lại từ script |
| m25 | `role` là thuộc tính suy ra nhưng thiếu dấu / | **Sửa** | Sửa bảng và Fig 4.2 |
| m26 | Trạng thái bàn "Occupied" không ai đặt | **Sửa (chữ)** | Bỏ giá trị này |
| m27 | Nút "My Orders" không có thao tác | **Sửa** | Bỏ nút, chụp lại Fig 4.6 |
| m28 | Cột Datatype hẹp làm vỡ chữ; tr. 108 in đậm cả đoạn | **Sửa** | Nới cột, bỏ in đậm |
