# Vấn đề còn mở sau khi thử "một ngày làm việc"

- **Ngày:** 22/12/2026. **Bản thử:** `team-base` (edbf39f, chưa push), SQLite, database riêng.
- **Cách thử:** 4 agent Haiku gọi thẳng vào app bằng test client, một lượt tự đóng vai trên giao diện, rồi một agent Opus 5.6 kiểm chứng lại và cố bác bỏ từng mục.
- **Kết quả kiểm chứng:** không mục nào bị bác bỏ. B, D, E, F, G, I đúng như ghi; A, C, H, J đúng một phần và đã sửa lại bên dưới. Verifier thêm M1–M8.
- **Chưa dùng trình duyệt thật** trong lượt kiểm chứng.

## Trạng thái sau đợt sửa (22/12/2026)

- **Đã sửa** trên `team-base` (chưa commit, 303 test qua trên MySQL 8.4.9; SQLite qua 302, bỏ qua 1 test chỉ dành cho MySQL): H, A, B, G, I, C, J, D, E, M3, F, M6, M7, toggle tài khoản thiếu `to`, và hàng đợi bếp dùng một truy vấn cho mọi đơn.
- **M1:** gắn nhãn "Visit ended" ở danh sách tiền mặt, thu ngân vẫn thu được.
- **M2:** không sửa code. Phải chạy `python manage.py run_jobs` cùng server thì đơn quá hạn mới tự hủy.
- **M5:** để nguyên, vì chưa có màn hình nào đặt bàn Inactive.
- **M8:** đã sửa sau đợt review: cấu hình SQLite dùng `transaction_mode: IMMEDIATE` và `timeout: 20`; trên MySQL không gặp lỗi khóa.
- **Đã bấm thử trên trình duyệt:** nhãn ở thu ngân và bếp, nút Confirm bị khóa, màn hình Waiter không báo lỗi, nút Sold Out, thông báo hết món ở trang chi tiết.
- **Word:** đã cập nhật chữ và vẽ lại hình 3.3, 3.8, 3.14, 3.23 trên `main` (worktree `.claude/worktrees/docx-main`, chưa commit; chưa mở bằng Word).
- **Một máy quét hai bàn cùng lúc:** tái hiện trên MySQL (giữ cả hai bàn, 50/50 lần), đã sửa bằng khóa theo máy (`GET_LOCK`), chạy lại 100/100 lần chỉ giữ một bàn. Máy quét lần đầu tiên (chưa có cookie) thì server chưa nhận ra là cùng một máy.
- **Thử đồng thời trên MySQL** (gọi thẳng hàm xử lý, mỗi luồng một kết nối): 10 máy quét một bàn, gửi một đơn 5 lần, gửi đơn trùng Release, Confirm trùng Release, Confirm trùng Reject, tiền mặt trùng ví điện tử, nhiều máy đổi bàn. Không lỗi, không deadlock, không sai dữ liệu.
- **Tốc độ** (`speed_check`, database `qrcafe_load`, 150 phiên, 300 request/phút trong 2 phút): 600/600 trả 200, p95 37 ms, lịch sử p95 45 ms, báo cáo p95 42 ms. Đạt mục §3.5. Giới hạn: chỉ đo request đọc, dùng `runserver` trên cùng một máy, không phải Gunicorn.
- **Đợt sửa sau khi session Opus test:** máy còn đơn ở bàn khác thì hiện cảnh báo kèm nút quay lại; giữ số lượng và ghi chú khi thêm món bị từ chối; nút "+" không còn báo thành công giả; số đếm không báo "offline"; lưu với id sai báo lỗi; hộp thoại Reject đúng với lượt đã kết thúc. 318/318 test qua trên MySQL; SQLite qua 317, bỏ qua 1.
- **Để lại:** một máy giữ hai bàn khi quét cùng lúc trên SQLite; thêm cùng món song song bị mất số lượng; cookie quá dài và `?cat=` quá dài gây 500.
- **Word:** đã bổ sung 12 chỗ chữ và vẽ lại hình 3.18 (chưa commit, chưa mở bằng Word).
- Bảng dưới đây mô tả lỗi **trước khi sửa**.

## 1. Nên sửa (theo thứ tự đề xuất)

| # | Mức | Vấn đề | Cách tái hiện | Chỗ sửa / gợi ý |
|---|---|---|---|---|
| H | TB | Ở trang chi tiết món, bấm "Add to Cart" khi món vừa hết thì quay về menu, giỏ trống, không báo gì. Ảnh hưởng **mọi khách** dùng trang này vì form không dùng HTMX (nút thêm ở menu thì có báo). | Mở trang chi tiết → bếp đánh dấu hết → bấm Add | `ordering/views.py:197-200`, `templates/customer/item_detail.html:15` |
| M1 | TB | Đơn chọn tiền mặt của bàn **đã nhả** vẫn xác nhận được ở thu ngân, thành `Paid` và vào bảng chuẩn bị, trong khi bàn đã có khách khác. | Khách chọn Cash → Release → khách mới quét bàn → thu ngân Confirm | `staff/services/cashier.py`. Nhóm chốt; nhẹ nhất là gắn nhãn "lượt đã kết thúc" |
| A | TB | Nhả bàn (hoặc tự nhả sau 2 giờ) không đụng tới đơn `Pending`: vẫn trong hàng đợi bếp, bếp Confirm được, khách không trả được. Sau khi Confirm, đơn tự hủy khi quá hạn 10 phút (nếu `run_jobs` hoặc trang thu ngân chạy), nên chỉ đơn chưa ai đụng mới nằm mãi. | Gửi đơn → Release → bếp Confirm | `staff/services/kitchen.py:28-35` (`confirm_order`): khóa dòng Table, từ chối nếu lượt không còn hoạt động. Bếp vẫn Reject được |
| B | TB | Một điện thoại quét bàn thứ hai thì bàn đầu vẫn bị khóa. Khách còn **mất dấu đơn cũ**: trang trạng thái báo "No orders yet", trang trả tiền 404, tab đang mở báo lỗi mỗi 5 giây (suy từ code). | Quét 01 → đặt món → quét 02 → máy khác quét 01 | `ordering/services.py:174-194` (`acquire_table_lock`): kết thúc lượt khác **chưa có đơn** của máy đó; lượt đã có đơn thì cảnh báo hoặc dẫn link về |
| G | Thấp–TB | Nút Sold Out của Manager chỉ đảo giá trị: trang cũ có thể **mở bán lại** món đã hết. | Bếp đánh dấu hết → Manager bấm Sold Out trên trang cũ | `management/services/menu.py:248` và nút trong `items_table.html` |
| I | Thấp | Thu ngân xác nhận đơn đã trả bằng ví điện tử thì nhận thông báo xanh "already confirmed": thu ngân đang cầm tiền có thể tưởng đã ghi nhận, khách trả hai lần. | Khách đổi sang ewallet → thu ngân bấm trên trang cũ | `staff/services/cashier.py`, nhánh `status == PAID` |
| C | Thấp | Khối "Tables in use without an order in this list" không theo bộ lọc (chỉ rối, nút vẫn đúng). Do commit `da1f7d7` hôm nay. | `/staff/history/?status=Cancelled&table=05` | `staff/services/history.py`: có lọc bàn thì chỉ hiện bàn đó; nếu không, ẩn khi lọc `status`, `method`, `q` |
| J | Thấp | "To" không hợp lệ và nhỏ hơn hôm nay (theo chuỗi, vd. `1999-01-01`) thì báo lỗi cả "From". Do commit `da1f7d7` hôm nay. | `/staff/history/?date_to=1999-01-01` | `staff/services/history.py:124` |
| D | Thấp | Giá `sNaN` làm lưu món lỗi 500 (chỉ với request tự chế). | Manager POST `price=sNaN` | `management/services/menu.py:83`: thêm `price.is_finite()` |
| M3 | Thấp | Thêm vài chỗ 500 ở quản lý menu: `category_id=²`, `id=²`, số dài 5000 chữ số. | GET `/staff/manage/menu/?category=²` | Chỗ dùng `isdigit()` rồi `int()` |
| E | Thấp | POST ẩn/hiện món thiếu `to` sẽ ẩn món (giao diện luôn gửi `to`). | POST `menu/items/<id>/active/` | `management/views/menu.py:87` |
| F | Thấp | Số đếm ở menu bên trái của nhân viên không tự cập nhật. | Từ chối đơn, không tải lại trang | `staff/base_staff.html` |

### Lưu ý khi sửa

- **A:** phương án "tự hủy đơn khi nhả bàn" trái hậu điều kiện UC12 trong file Word (theo verifier), và trang lịch sử sẽ ghi sai lý do "Payment deadline expired".
- **B:** bản thử của verifier chưa khóa hai dòng Table theo thứ tự cố định; bản thật cần làm vậy. Giỏ chưa gửi ở bàn đầu sẽ mất.
- **C:** không dùng `context["filtered"]` (form luôn gửi ngày). `tests_history.py:505-513` cần khối này khi lọc `status=Pending&table=42`.
- Cách sửa A–E đã được thử trên bản sao và qua bộ 277 test; repo chưa đổi.

## 2. Nhẹ hơn (verifier tìm thêm)

| # | Vấn đề |
|---|---|
| M2 | Không chạy `run_jobs` thì lịch sử vẫn hiện đơn quá hạn là `Awaiting Payment`; số đếm của trang thu ngân tính trước khi hết hạn đơn. |
| M4 | Một máy có thể khóa cả 10 bàn nếu có link QR (sửa B sẽ chặn được). |
| M5 | Bàn chuyển Inactive giữa lượt vẫn gửi được đơn (hiện chưa có màn hình đặt Inactive). |
| M6 | Thêm 15 vào dòng đã có 15 thì báo "Added 15 ×" nhưng dòng dừng ở 20. |
| M7 | Từ chối đơn sau khi nhả bàn vẫn báo "customer can see the reason". |
| M8 | **Chỉ SQLite:** nhiều thao tác ghi cùng lúc bị `database is locked` (dữ liệu không sai). Đáng lưu ý nếu demo bằng SQLite và có `run_jobs`. |

## 3. Chưa kiểm được (ghi trước đợt MySQL)

- MySQL 8: chưa chạy test, chưa đo tốc độ, chưa thử khóa dòng khi nhiều người bấm cùng lúc (kể cả khóa đề xuất cho A).
- Điện thoại thật qua Wi-Fi, Safari, Firefox.
- Trên giao diện: ví điện tử, thẻ, nhả bàn, khóa Waiter đang giữ việc, upload ảnh, nút Today của báo cáo.
- Deploy: quyền ghi `ui/media/`, sao lưu ảnh upload.

## 4. Việc nhóm cần chốt

- A và M1: xử lý đơn của lượt đã kết thúc ra sao.
- B: lượt đã có đơn thì làm gì khi khách quét bàn khác.
- Bảng A trong báo cáo giao việc, và các sửa file Word đi kèm.
- Trang bìa, `[Name]`, số thành viên; hình 3.2, 4.13, 4.11b; câu UC13 S1.
- `team-base` chưa có commit `dad9446` ("Round 6") của `main`, merge vào `main` sẽ conflict.

## 5. Đã thử và chạy đúng (chưa kiểm chứng lại)

QR sai và bàn Inactive; hai máy cùng bàn; số lượng bất thường; gửi đơn hai lần; đổi giá, hết món, ẩn món khi đang trong giỏ; quá hạn thanh toán; xác nhận tiền hai lần; đổi phương thức trả; khách trả đơn bàn khác; phục vụ đăng xuất, bị khóa, đổi vai, hết phiên; bấm Served hai lần; thẻ bếp cũ; lý do từ chối rỗng hoặc quá dài; phân quyền theo vai; báo cáo khớp số tính độc lập, kể cả đơn lúc 23:59 và 00:00; tài khoản trùng tên, mật khẩu ngắn; ảnh giả, ảnh cụt, ảnh quá lớn; xóa liên hệ sau 7 ngày.

## 6. Đợt mô phỏng ngẫu nhiên: harness + 5 agent Haiku theo vai (22/12/2026)

- **Harness:** `ui/tools/day_sim.py` (gọi qua HTTP; chế độ `chaos` chạy ngẫu nhiên, `check` kiểm tra bất biến dữ liệu). Chỉ chạy trên database có tên chứa `sim`, `test` hoặc `load`.
- **Môi trường:** MySQL 8.4.9, database `qrcafe_sim`, `runserver` + `run_jobs`, hạn trả tiền 2 phút, hạn nhả bàn 3 phút.
- **Kết quả chung:** đợt ngẫu nhiên khoảng 32.000 request và đợt 5 agent khoảng 1.200 request: không có 500, log server không có exception, 0 bất biến bị vỡ (các dòng status 0 trong nhật ký là do agent gõ sai đường dẫn trong Git Bash).

### Lỗi đã tự tái hiện

| # | Mức | Vấn đề | Gợi ý sửa |
|---|---|---|---|
| S1 | **Cao** | Trên trình duyệt, manager không lưu được món (thêm hoặc sửa) với giá bình thường: ô giá có `min="1" step="1000"` nên chỉ 1, 1001, 2001… hợp lệ; 45000, 30000 bị từ chối với "Enter a price above 0". Có từ commit đầu; test qua HTTP không thấy được. | `ui/templates/staff/manage/menu.html:62`: đổi `step` (ví dụ `step="1"`, hoặc `min="1000"`). |
| S2 | TB | Một form thêm món gửi nhiều lần tạo nhiều món giống hệt (4 lần cùng lúc ra 4 món; bấm đúp trên trình duyệt ra 2 món). | Khóa nút Save khi đang gửi; cân nhắc chặn trùng tên ở server. |
| S3 | TB | Thêm cùng một món cùng lúc: giỏ có nhiều dòng trùng (19/20 lần), vượt trần 20 ly (10/10 lần với 4×15), đôi khi mất số lượng. | `add_to_cart` trong `ordering/services.py`: khóa dòng giỏ (`select_for_update`) trước khi đọc dòng món. |
| S4 | TB | Waiter đăng nhập lại trên cùng máy (phiên cũ vẫn còn hiệu lực) rồi đăng xuất: hệ thống coi là còn trực, việc không chuyển cho người khác, có thể tới 12 giờ. | Khi đăng nhập, vô hiệu phiên đang nằm trong cookie của máy đó. |

### Agent báo, chưa tự kiểm chứng (đều nhẹ)

- Confirm/Reject mã đơn không tồn tại trả "was already processed".
- Thêm món không tồn tại hoặc thuộc danh mục đã ẩn báo "sold out or unavailable".
- Ghi chú dài hơn 255 ký tự bị cắt, không báo.
- "Order is not awaiting cash payment." không nêu số đơn.
- Lịch sử từ chối `date_from=0001-01-01` với thông báo "sai định dạng".

### Hành vi đúng thiết kế, nhóm có thể cân nhắc

- Phiên bàn hết hạn do không hoạt động thì khách mất quyền xem đơn còn mở (hạn thật là 120 phút nên khó gặp).

### Trạng thái sửa S1–S4 (22/12/2026)

- **S1 đã sửa:** ô giá `step="1"`. Bấm trên trình duyệt: thêm món giá 45000 thành công.
- **S2 đã sửa ở giao diện:** nút Save khóa khi đang lưu; bấm đúp chỉ tạo 1 món. Server vẫn nhận nếu cùng form được gửi từ hai tab hoặc bằng script (tên món không bắt buộc duy nhất theo đặc tả).
- **S3 đã sửa:** khóa dòng giỏ trong thêm/sửa/xóa; 10/10 lần thêm đồng thời không còn dòng trùng.
- **S4 đã sửa:** đăng nhập thành công thì kết thúc phiên cũ trên cùng máy. Phiên trên máy khác vẫn giữ (đúng thiết kế).
- **Test:** 329/329 trên MySQL 8.4.9; SQLite qua 323, bỏ qua 6 test chỉ dành cho MySQL. Chưa commit.
- **Còn mở, chưa sửa:** sửa ghi chú cho trùng với dòng khác cùng món thì hai dòng không gộp, tổng có thể vượt 20 ly.

## 7. Đợt ngẫu nhiên lần hai, sau khi sửa khóa đăng nhập và giới hạn đơn (22/12/2026)

- Khoảng 24.000 request ngẫu nhiên và 5 agent Haiku theo vai, MySQL 8.4.9: không có 500, log server không có exception, 0 bất biến bị vỡ.
- Giữ đúng: trần 20 ly/dòng, 100 món và 50 dòng/đơn, tổng đơn tối đa; khóa đăng nhập sau 5 lần sai (kể cả 8 request cùng lúc); trình duyệt quen vẫn đăng nhập được khi tên bị khóa từ nơi khác; đăng xuất thì việc chuyển sang Waiter còn trực; thu tiền, confirm, giao món không bị ghi hai lần.
- **Còn mở:** sửa ghi chú cho trùng dòng khác thì không gộp (đã có 22 ly cùng món, cùng ghi chú).
- **Đúng đặc tả, nhóm có thể cân nhắc:** bếp vẫn confirm được đơn có món đã hết, thẻ đơn không cảnh báo (REQ-10 không tự bỏ món khỏi đơn Pending).
- **Nhẹ:** confirm/reject mã đơn không tồn tại báo "already processed"; `POST pay` khi đơn còn Pending chuyển trang mà không báo gì (giao diện không hiện nút trả tiền lúc đó).
- **Không tái hiện được:** thông báo cũ hiện lại ở trang sau.
