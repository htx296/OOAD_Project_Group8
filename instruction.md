# Hướng dẫn chạy giao diện QR Cafe Ordering System (`ui/`)

Tài liệu hướng dẫn từng bước để cài đặt, chạy giao diện MVP trên máy local (Windows PowerShell), test đa vai trò và mở link HTTPS cho điện thoại / người mạng ngoài quét QR.

> **Lưu ý:** Sau khi hoàn tất MVP, hệ thống chạy trên database thật (SQLite fallback cho local hoặc MySQL 8.0), không còn dùng dữ liệu giả (file `mock_data.py` đã được xóa). Đường dẫn gốc `/` **không có route** nên truy cập `http://127.0.0.1:8000/` sẽ trả `404` — hãy mở đúng URL QR bàn hoặc `/staff/login/`.

---

## 1. Yêu cầu trước khi chạy

- **Python 3.12+** (đã kiểm thử trên Python 3.14.2 Windows).
- **PowerShell** (Windows) hoặc terminal Linux/macOS (đổi đường dẫn `.venv/bin/...` tương ứng).
- *(Tùy chọn)* **Cloudflare Tunnel (`cloudflared`)** nếu muốn cho điện thoại dùng 4G/Wi-Fi khác quét mã QR.
- *(Tùy chọn)* **MySQL 8.0** nếu muốn chạy giống môi trường production/staging (mặc định local dùng SQLite).

---

## 2. Cài đặt lần đầu (chỉ làm 1 lần)

Mở PowerShell tại thư mục gốc của repo (`OOAD_Project_Group8`):

```powershell
cd ui

# 1. Tạo virtual environment và cài dependencies
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Tạo file cấu hình .env từ mẫu
Copy-Item .env.example .env

# 3. Tạo bảng database (14 bảng nghiệp vụ, bảng khóa đăng nhập `staff_login_throttles` + bảng Django)
.\.venv\Scripts\python.exe manage.py migrate

# 4. Seed dữ liệu mẫu (4 role, 4 tài khoản staff, 10 bàn, 3 danh mục, 10 món)
.\.venv\Scripts\python.exe manage.py seed_demo --base-url http://127.0.0.1:8000 --password "<mat-khau-dev-tu-8-ky-tu>"

# 5. Xuất ảnh mã QR (table_01.png .. table_10.png) vào ui\qr_codes\
.\.venv\Scripts\python.exe manage.py generate_qr --base-url http://127.0.0.1:8000 --output-dir qr_codes
```

### Kiểm tra file `ui/.env`

Đảm bảo `ui/.env` có các dòng sau khi chạy local:

```env
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,.trycloudflare.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com
DB_ENGINE=sqlite
```

> Nếu thiếu `ui/.env`, `settings.py` mặc định `DJANGO_DEBUG=False` nên Django **không tải file tĩnh CSS/JS** khi chạy `runserver`.  
> Khi muốn dùng MySQL 8.0, đổi `DB_ENGINE=mysql` và điền `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` rồi chạy lại `migrate` + `seed_demo`.

---

## 3. Chạy server local

```powershell
cd ui
.\.venv\Scripts\python.exe manage.py runserver
```

Mở **cửa sổ PowerShell thứ hai** và giữ nó chạy song song. Thiếu cửa sổ này thì đơn quá hạn không tự huỷ và đơn `Ready` đang chờ không được gán lại:

```powershell
cd ui
.\.venv\Scripts\python.exe manage.py run_jobs
```

*(Cho thiết bị cùng Wi-Fi truy cập: xem "Trường hợp 2" bên dưới. Cho máy ở mạng khác: xem mục 6.)*

### In nhanh danh sách URL QR của cả 10 bàn

```powershell
cd ui
.\.venv\Scripts\python.exe manage.py shell -c "from ordering.models import Table; print('\n'.join(f'Ban {t.table_number}: {t.qr_code_url}' for t in Table.objects.order_by('table_number')))"
```

### Sinh / cập nhật ảnh mã QR (`generate_qr`)

Lệnh `generate_qr` giữ nguyên `table_token` cũ trong DB, cập nhật `qr_code_url` theo `--base-url` (bỏ qua bàn `Inactive`), và xuất ảnh `table_01.png` .. `table_10.png` vào `ui\qr_codes\` (thư mục này đã được `.gitignore` chặn).

**Trường hợp 1 — Test trên cùng máy (local):**
```powershell
cd ui
.\.venv\Scripts\python.exe manage.py generate_qr --base-url http://127.0.0.1:8000 --output-dir qr_codes
```

**Trường hợp 2 — Điện thoại cùng mạng Wi-Fi / LAN:**
1. Tìm IPv4 của máy chạy server:
   ```powershell
   ipconfig
   ```
   *(Lấy dòng `IPv4 Address` của card Wi-Fi/Ethernet, ví dụ `192.168.1.25`.)*
2. Thêm IP đó vào `DJANGO_ALLOWED_HOSTS` trong `ui\.env`:
   ```env
   DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,192.168.1.25,.trycloudflare.com
   ```
3. Sinh QR theo IP LAN và chạy server lắng nghe mọi interface (chỉ làm ở mạng tin cậy, vì ai cùng Wi-Fi cũng vào được):
   ```powershell
   cd ui
   .\.venv\Scripts\python.exe manage.py generate_qr --base-url http://192.168.1.25:8000 --output-dir qr_codes
   .\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
   ```

Nếu điện thoại không vào được dù cùng Wi-Fi: bấm **Allow** khi Windows hỏi quyền cho Python, hoặc mở PowerShell **Run as administrator** và chạy lệnh dưới (test xong thì xoá bằng `Remove-NetFirewallRule -DisplayName "QRCafe 8000"`):

```powershell
New-NetFirewallRule -DisplayName "QRCafe 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress LocalSubnet -Profile Any -Action Allow
```

**Trường hợp 3 — Điện thoại mạng ngoài (Cloudflare Tunnel / domain HTTPS):**
```powershell
cd ui
.\.venv\Scripts\python.exe manage.py generate_qr --base-url https://<ten-tunnel>.trycloudflare.com --output-dir qr_codes
```

**Các tham số của `generate_qr`:**
- `--base-url <url>`: URL gốc gắn vào mã QR (mặc định đọc biến `APP_BASE_URL` trong `.env`, nếu không có thì dùng `http://localhost:8000`).
- `--output-dir <dir>`: thư mục xuất ảnh PNG (mặc định `ui\qr_codes\`).

**Mẹo kiểm tra:**
- Nếu muốn mở thẳng ảnh QR bàn 01: `Invoke-Item qr_codes\table_01.png`
- Nếu đổi sang URL tunnel mới mà quét ảnh cũ bị lỗi → chạy lại `generate_qr` với `--base-url` mới (không cần xóa/tạo lại bàn).

---

## 4. Danh sách URL & Tài khoản Staff

### Tài khoản staff mẫu (từ `seed_demo`)

| Username | Role | Họ tên | Trang đích sau khi đăng nhập |
|---|---|---|---|
| `manager.hoa` | `Manager` | Nguyen Thi Hoa | `/staff/manage/menu/` *(vào được cả Cashier & History)* |
| `cashier.minh` | `Cashier` | Tran Van Minh | `/staff/cashier/` |
| `kitchen.tuan` | `Kitchen` | Le Anh Tuan | `/staff/kitchen/queue/` |
| `waiter.lan` | `Waiter` | Vo Ngoc Lan | `/staff/waiter/tasks/` |
| `waiter.khoa` | `Waiter` | Dang Minh Khoa | `/staff/waiter/tasks/` *(chỉ có sau khi chạy `seed_orders`)* |

Mật khẩu là giá trị bạn đã truyền qua `--password` (hoặc biến môi trường `SEED_DEMO_PASSWORD`) khi chạy `seed_demo`. Muốn đổi mật khẩu cho 4 tài khoản demo, chạy lại:

```powershell
.\.venv\Scripts\python.exe manage.py seed_demo --password "<mat-khau-moi>"
```

### Các URL chính

| Đối tượng | URL | Ghi chú |
|---|---|---|
| **Khách hàng (quét QR)** | `http://127.0.0.1:8000/t/<table_token>/` | Lấy từ lệnh in ở mục 3 hoặc ảnh trong `ui\qr_codes\` |
| Menu / Giỏ / Trạng thái | `/menu/`, `/cart/`, `/order/status/` | Bắt buộc quét QR trước (chưa có phiên → `/session-expired/`) |
| **Đăng nhập Staff** | `http://127.0.0.1:8000/staff/login/` | Tự điều hướng về màn hình đúng vai trò |
| Kitchen | `/staff/kitchen/queue/`, `/staff/kitchen/prep/`, `/staff/kitchen/availability/` | Duyệt đơn, pha chế, tồn kho |
| Cashier | `/staff/cashier/`, `/staff/history/`, `/staff/history/<order_id>/` | Xác nhận tiền mặt, lịch sử hôm nay, chi tiết đơn & **Release table** |
| Waiter | `/staff/waiter/tasks/` | Đơn `Ready` được tự động phân công |
| Manager | `/staff/manage/menu/`, `/staff/manage/accounts/`, `/staff/manage/reports/` | Quản lý món, danh mục, tài khoản và báo cáo; truy cập được cả `/staff/cashier/` & `/staff/history/` |
| Health check | `http://127.0.0.1:8000/healthz/` | Trả JSON `{"status": "ok"}` (200) |

---

## 5. Cách test trọn luồng E2E trên 1 máy

> **Quan trọng:** Các tab trong **cùng một profile trình duyệt** dùng chung cookie `staff_session_token`. Nếu tab 1 đăng nhập Waiter và tab 2 đăng nhập Kitchen trên cùng Chrome thường, tab 1 sẽ ghi đè cookie và bị **`403 Forbidden`** khi tự động poll.

Hãy tách mỗi vai trò ra **1 profile / trình duyệt riêng**:

1. **Chrome thường (Waiter):** đăng nhập `waiter.lan` → mở `/staff/waiter/tasks/` *(giữ online để hệ thống auto-assign chọn được Waiter)*.
2. **Chrome Incognito (Kitchen):** đăng nhập `kitchen.tuan` → mở `/staff/kitchen/queue/`.
3. **Edge / Firefox / Chrome Profile 2 (Cashier):** đăng nhập `cashier.minh` → mở `/staff/cashier/`.
4. **Profile khác / Điện thoại (Customer):** mở URL `/t/<table_token>/` của bàn 01.

**Trình tự test chuẩn:**
1. **Customer:** thêm món (thử thêm cùng 1 món 2 ghi chú khác nhau → vào `/cart/` thấy 2 dòng riêng) → bấm **Submit Order** → tự chuyển sang `/order/<id>/status/` (poll mỗi 5s).
2. **Kitchen (Order Queue):** bấm **Confirm** → Customer thấy nút **Pay Now**.
3. **Customer:** bấm **Pay Now** → chọn:
   - **Cash:** sang tab **Cashier** bấm **Confirm Cash Received** → đơn sang Kitchen Preparation.
   - **E-wallet / Bank card (mô phỏng):** nhảy thẳng `Paid`, không hiện trên Cashier.
4. **Kitchen (Preparation):** bấm **Start Preparing** → **Mark Ready** → tự gán cho `Vo Ngoc Lan`.
5. **Waiter:** thấy đơn xuất hiện → bấm **Confirm Served** → trang theo dõi của Customer chuyển `Served` và **ngừng poll `/tracker/`**.
6. **Cashier (`/staff/history/`):** bấm **View Details** xem chi tiết + timeline thật; bấm **Release table** → khi Customer bấm tiếp hoặc tải lại trang thì được chuyển sang `/session-expired/`, và thiết bị khác quét lại QR bàn 01 vào được `/menu/`.

---

## 6. Public ra Internet (máy ở mạng khác truy cập được)

Cách làm: server chạy trên máy bạn, **Cloudflare Quick Tunnel** cấp một địa chỉ HTTPS công khai trỏ về nó. Không cần tài khoản, không cần mở port router, không cần sửa tường lửa. Đây là cách để demo; triển khai lâu dài trên VPS xem [docs/05_mvp_runbook.md](docs/05_mvp_runbook.md).

> **Bất kỳ ai có link đều vào được**, kể cả trang đăng nhập nhân viên. Vì vậy phải tắt debug và dùng mật khẩu mạnh (bước 2 và 3).

### Cách nhanh — một lệnh

Làm bước 1 và bước 2 bên dưới một lần, sau đó mỗi lần demo chỉ cần:

```powershell
cd ui
.\.venv\Scripts\python.exe tools\run_public.py
```

**Chạy trước giờ demo ít nhất 30 phút và giữ nguyên cửa sổ đó.** Cloudflare có khi cần hơn 10 phút mới kích hoạt địa chỉ mới; script tự chờ rồi mới hiện QR. Tắt đi chạy lại là phải chờ từ đầu với địa chỉ khác.

Lệnh này mở tunnel, sinh lại QR theo địa chỉ mới, chạy web server (debug tắt) và tác vụ nền, rồi mở trang có QR của mọi bàn (`ui\qr_codes\demo\index.html`, in được). `Ctrl+C` để tắt tất cả. Thêm `--local` để chạy thử trên máy mình, không mở ra Internet. Log ở `ui\logs\public_*.log`.

Bước 3 bên dưới là cách làm tay, dùng khi cần tìm lỗi.

### Bước 1 — Cài `cloudflared` (1 lần)

```powershell
winget install --id Cloudflare.cloudflared
```

Cài xong mở lại PowerShell.

### Bước 2 — Đổi mật khẩu nhân viên

```powershell
cd ui
.\.venv\Scripts\python.exe manage.py seed_demo --password "<mat-khau-manh-it-nhat-12-ky-tu>"
```

Lệnh này chỉ đổi 4 tài khoản `manager.hoa`, `cashier.minh`, `kitchen.tuan`, `waiter.lan`. **Các tài khoản khác** (ví dụ `waiter.khoa` do `seed_orders` tạo, hoặc tài khoản tự thêm) vẫn giữ mật khẩu cũ: đăng nhập Manager → `/staff/manage/accounts/` để đổi mật khẩu hoặc khoá.

Muốn database sạch cho buổi demo (không đụng dữ liệu đang test), đặt `$env:SQLITE_PATH = "public.sqlite3"` trong cửa sổ đang dùng ở bước này **và** trong cửa sổ 2, 3 bên dưới, rồi chạy `manage.py migrate` trước `seed_demo`.

### Bước 3 — Ba cửa sổ PowerShell

**Cửa sổ 1 — tunnel:**

```powershell
cloudflared tunnel --url http://127.0.0.1:8000
```

Copy địa chỉ dạng `https://ten-ngau-nhien.trycloudflare.com`.

**Cửa sổ 2 — web server (debug tắt):**

```powershell
cd ui
$env:DJANGO_DEBUG = "False"
$env:DJANGO_SECRET_KEY = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
$env:DJANGO_ALLOWED_HOSTS = "127.0.0.1,localhost,.trycloudflare.com"
$env:DJANGO_CSRF_TRUSTED_ORIGINS = "https://*.trycloudflare.com"
.\.venv\Scripts\python.exe manage.py generate_qr --base-url https://ten-ngau-nhien.trycloudflare.com
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --insecure
```

`--insecure` để `runserver` vẫn phát CSS/JS khi debug tắt. Các biến `$env:` chỉ có tác dụng trong cửa sổ đó và được ưu tiên hơn `ui\.env`.

**Cửa sổ 3 — tác vụ nền** (huỷ đơn quá hạn, giải phóng bàn, gán phục vụ):

```powershell
cd ui
$env:DJANGO_DEBUG = "True"
.\.venv\Scripts\python.exe manage.py run_jobs
```

### Bước 4 — Gửi cho người dùng

- **Khách:** gửi ảnh `ui\qr_codes\table_01.png` (hoặc bàn khác) để họ quét.
- **Nhân viên:** `https://ten-ngau-nhien.trycloudflare.com/staff/login/`.
- Kiểm tra nhanh từ điện thoại dùng 4G: `.../healthz/` phải trả `{"status": "ok"}`.
- Người trên máy chủ cũng nên dùng link HTTPS này (khi debug tắt, cookie chỉ gửi qua HTTPS).

### Giới hạn và khi xong

- Địa chỉ **đổi mỗi lần chạy lại** `cloudflared` → chạy lại `generate_qr` với địa chỉ mới.
- Máy bạn phải bật, có mạng, không ngủ; tắt một trong ba cửa sổ là hệ thống không còn đầy đủ.
- Khi debug tắt, **ảnh món do Manager tải lên không hiển thị** (`runserver` chỉ phát thư mục `media/` khi debug).
- Ai biết tên đăng nhập có thể nhập sai nhiều lần để khoá tài khoản đó 5 phút.
- Xong demo: nhấn `Ctrl+C` ở cả ba cửa sổ.

---

## 7. Kiểm tra tự động & Xử lý lỗi thường gặp

### Chạy kiểm tra chốt
```powershell
cd ui
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test config staff management ordering
```

### Lỗi thường gặp

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `404` khi mở `http://127.0.0.1:8000/` | Project không có route `/` | Mở `/t/<table_token>/` (khách) hoặc `/staff/login/` (nhân viên) |
| Giao diện mất CSS/JS | Thiếu `ui/.env` nên `DEBUG=False` | Copy `.env.example` → `.env`, đảm bảo `DJANGO_DEBUG=True` |
| `403` trên `/staff/waiter/tasks/list/` (hoặc queue/cashier) | Mở 2 role trong cùng 1 profile trình duyệt làm ghi đè cookie | Tách mỗi role sang 1 profile / Incognito / trình duyệt khác |
| Phục vụ đã tắt máy nhưng đơn vẫn gán cho họ | Hệ thống coi còn phiên đăng nhập là còn làm việc (tối đa 12 giờ) | Bấm **Logout** khi hết ca, hoặc Manager khoá tài khoản |
| `403 CSRF verification failed` qua HTTPS tunnel | Thiếu `DJANGO_CSRF_TRUSTED_ORIGINS` | Kiểm tra `DJANGO_CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com` trong `ui/.env` và restart `runserver` |
| `Table XX Is In Use` | Thiết bị khác đang giữ khóa bàn (timeout 2 giờ) | Vào Cashier `/staff/history/` bấm **Release table** |
| Tự chuyển sang `/session-expired/` | Chưa quét QR, sai `device_token`, quá 2h idle, hoặc Cashier đã Release bàn | Quét lại mã QR `/t/<table_token>/` |
| Đơn tự chuyển `Cancelled` | Quá `PAYMENT_WINDOW_MINUTES` (10 phút) chưa thanh toán | Đặt đơn mới và thanh toán trong 10 phút |
| Không thấy Waiter được gán khi `Mark Ready` | Chưa có tài khoản `Waiter` nào đang đăng nhập hợp lệ | Đăng nhập `waiter.lan` trên 1 trình duyệt riêng trước khi bấm `Mark Ready` |

---

## 8. Tài liệu liên quan

- [docs/04_url_htmx_contract.md](docs/04_url_htmx_contract.md) — Contract URL, HTMX, enum, cookie và lỗi.
- [docs/05_mvp_runbook.md](docs/05_mvp_runbook.md) — Runbook MySQL 8.0, deploy/rollback VPS staging và checklist nghiệm thu M2.
- File log local: `ui/logs/qrcafe.log` (đã ẩn secret và được `.gitignore` chặn).
