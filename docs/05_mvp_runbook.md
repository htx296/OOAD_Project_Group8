# Runbook Vận Hành MVP & Checklist Nghiệm Thu M2 (`MVP-15`)

**Dự án:** QR Code-Based Dine-In Cafe Ordering System (OOAD Project – Group 8)  
**Phạm vi:** Hướng dẫn chạy local (SQLite / MySQL 8.0), cấu hình `.env`, deploy/rollback VPS staging, và checklist nghiệm thu M2.

---

## 1. Chạy Local Development

### 1.1. Cài đặt lần đầu
```powershell
cd ui
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
```
*(Chỉnh sửa `ui/.env` trước khi chạy. Mặc định `.env.example` đặt `DJANGO_DEBUG=True` và `DB_ENGINE=sqlite` để chạy local ngay mà không cần MySQL.)*

### 1.2. Migrate, Seed dữ liệu, Sinh QR & Chạy server
```powershell
cd ui
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo --base-url http://127.0.0.1:8000 --password "<your-dev-password>"
.\.venv\Scripts\python.exe manage.py generate_qr --base-url http://127.0.0.1:8000 --output-dir qr_codes
.\.venv\Scripts\python.exe manage.py runserver
```

- **Khách hàng:** mở URL `/t/<table_token>/` của bàn tương ứng (xem bằng lệnh dưới):
  ```powershell
  .\.venv\Scripts\python.exe manage.py shell -c "from ordering.models import Table; print('\n'.join(f'{t.table_number}: {t.qr_code_url}' for t in Table.objects.order_by('table_number')))"
  ```
- **Nhân viên:** mở `http://127.0.0.1:8000/staff/login/`
- **Health check:** mở `http://127.0.0.1:8000/healthz/`

> **Lưu ý khi test nhiều role cùng lúc trên local:** Mỗi role (`Kitchen`, `Cashier`, `Waiter`, `Customer`) phải mở trên **1 profile/cookie jar riêng** (Chrome thường / Incognito / Edge / Firefox) vì cookie `staff_session_token` được dùng chung giữa các tab cùng profile.

### 1.3. Chuyển sang MySQL 8.0 local (hoặc staging)
Đặt trong `ui/.env`:
```env
DB_ENGINE=mysql
DB_NAME=qrcafe
DB_USER=qrcafe_user
DB_PASSWORD=<strong-db-password>
DB_HOST=127.0.0.1
DB_PORT=3306
```
Tạo database UTF-8 trước khi migrate:
```sql
CREATE DATABASE qrcafe CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
Cài thêm driver: `pip install -r requirements-mysql.txt`. Sau đó chạy lại `manage.py migrate` và `seed_demo`.

### 1.4. Kiểm tra tự động
```powershell
cd ui
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test config staff management ordering
```

---

## 2. Biến môi trường (`ui/.env`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DJANGO_SECRET_KEY` | — | Bắt buộc khi `DJANGO_DEBUG=False` (thiếu thì server không khởi động); đặt chuỗi ngẫu nhiên mạnh trên staging/prod |
| `DJANGO_DEBUG` | `False` | `True` cho local dev, **`False`** trên staging/prod |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Danh sách domain cách nhau dấu phẩy |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | — | Danh sách origin cho HTTPS proxy/tunnel (vd `https://*.trycloudflare.com`) |
| `DB_ENGINE` | `sqlite` | Đặt `mysql` để dùng MySQL 8.0 |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | — | Thông tin kết nối MySQL 8.0 |
| `PAYMENT_WINDOW_MINUTES` | `10` | Thời hạn đếm ngược thanh toán sau Kitchen Confirm |
| `TABLE_LOCK_TIMEOUT_MINUTES` | `120` | Safety net tự nhả khóa bàn sau 2 giờ idle |
| `STAFF_SESSION_HOURS` | `12` | Thời hạn hiệu lực cookie `staff_session_token` |
| `LOG_DIR` | `logs` | Thư mục lưu `qrcafe.log` (đường dẫn tương đối tính từ `ui/`) |
| `DJANGO_SECURE_SSL_REDIRECT` | `False` | Đặt `True` trên staging/prod sau Nginx HTTPS |
| `APP_BASE_URL` | `http://localhost:8000` | URL gốc dùng cho `generate_qr` |
| `SEED_DEMO_PASSWORD` | — | Mật khẩu truyền cho `seed_demo` khi `DEBUG=False` |

---

## 3. Tài khoản demo được tạo bởi `seed_demo`

| Username | Vai trò (`Role.role_name`) | Trang đích sau login | Quyền truy cập |
|---|---|---|---|
| `manager.hoa` | `Manager` | `/staff/manage/menu/` | Management + Cashier + History *(kế thừa Cashier)* |
| `cashier.minh` | `Cashier` | `/staff/cashier/` | Cash Verification + Orders & Transactions + Release table |
| `kitchen.tuan` | `Kitchen` | `/staff/kitchen/queue/` | Order Queue + Preparation + Item Availability |
| `waiter.lan` | `Waiter` | `/staff/waiter/tasks/` | Service Tasks được gán |

*(Không lưu mật khẩu cố định trong repo/tài liệu; truyền qua `--password` hoặc biến môi trường `SEED_DEMO_PASSWORD`.)*

---

## 4. Deploy & Rollback VPS Staging

1. **Cấu hình VPS lần đầu:**
   - Cài MySQL 8.0, Python 3.12, Nginx, Certbot SSL.
   - Copy [nginx_qrcafe.conf](../deploy/nginx_qrcafe.conf) → `/etc/nginx/sites-available/qrcafe` (thay `staging.example.com`, `/opt/qrcafe`, đường dẫn chứng chỉ SSL), reload Nginx.
   - Copy [gunicorn.service](../deploy/gunicorn.service) → `/etc/systemd/system/gunicorn.service`, enable & start sau khi tạo `ui/.env` (`DJANGO_DEBUG=False`, `DJANGO_SECURE_SSL_REDIRECT=True`, `DB_ENGINE=mysql`).
   - Copy [qrcafe-jobs.service](../deploy/qrcafe-jobs.service) → `/etc/systemd/system/qrcafe-jobs.service`, rồi `sudo systemctl daemon-reload && sudo systemctl enable --now qrcafe-jobs`. Service này chạy `manage.py run_jobs` (hủy đơn quá hạn thanh toán, nhả bàn idle, phân công lại Waiter, xóa thông tin liên hệ cũ). Không có nó thì các việc này không tự chạy. Chỉ chạy **một** instance.
   - User chạy `deploy.sh`/`rollback.sh` cần quyền `sudo` cho: `systemctl restart gunicorn`, `install` file unit vào `/etc/systemd/system/`, `systemctl daemon-reload`, `systemctl enable|restart|disable qrcafe-jobs`.
   - Cấp quyền thực thi: `chmod +x deploy/deploy.sh deploy/rollback.sh`.
2. **Deploy release mới theo Git tag:**
   ```bash
   HEALTH_URL="https://<staging-domain>/healthz/" ./deploy/deploy.sh v1.0.0
   ```
   Script sẽ: backup MySQL (`MYSQL_PWD`) → checkout tag → `pip install -r ui/requirements-mysql.txt` → `migrate --noinput` → `collectstatic --noinput` → `sudo systemctl restart gunicorn` → `curl --retry 5 --retry-delay 1 --retry-all-errors` kiểm tra `/healthz/`. Nếu fail sẽ tự động gọi `rollback.sh <prev_tag> <backup_file>`. Sau khi `/healthz/` đạt, script cài lại file unit, `daemon-reload`, `enable`, `restart qrcafe-jobs` và kiểm tra `systemctl is-active`. Nếu bước này fail, script thoát mã lỗi nhưng **không** rollback (web vẫn chạy bản mới).
   - **Lần deploy đầu tiên có `qrcafe-jobs`:** `deploy.sh` đang nằm trên VPS là bản cũ và bash chạy hết bản cũ đó dù đã checkout tag mới, nên service chưa được cài. Cài tay theo mục 1 (hoặc chạy lại `deploy.sh` với cùng tag).
3. **Rollback thủ công:**
   ```bash
   HEALTH_URL="https://<staging-domain>/healthz/" ./deploy/rollback.sh v0.9.0 backups/db_YYYYMMDD_HHMMSS.sql.gz
   ```
4. **Kiểm tra trạng thái sau deploy/rollback:** (`/healthz/` chỉ kiểm tra web + database, không biết job nền có chạy hay không)
   ```bash
   systemctl status gunicorn qrcafe-jobs
   journalctl -u qrcafe-jobs -n 50          # tìm dòng "The job ... failed": service vẫn active dù một job lỗi
   ```
5. **Kiểm tra log không lộ secret:**
   ```bash
   grep -iE "password|session_token|device_token" /opt/qrcafe/ui/logs/qrcafe.log || echo "Clean"
   ```

---

## 5. Checklist Nghiệm Thu M2 (Trên MySQL 8.0 + 2 Thiết bị thật)

- [ ] **Schema MySQL 8.0:** `SHOW TABLES;` đủ 14 bảng nghiệp vụ và bảng `staff_login_throttles`; `SHOW INDEX` đủ 9 indexes theo §4.3.2 (`orders(status, created_at)`, `orders(table_session_id)`, `UNIQUE orders(request_id)`, `order_items(order_id)`, `cart_items(cart_id)`, `UNIQUE payments(order_id)`, `service_events(waiter_id, served_at)`, `staff_sessions(staff_id)`, `table_sessions(table_id, is_active)`).
- [ ] **Rollback migration:** `migrate ordering zero && migrate management zero && migrate staff zero && migrate` chạy sạch trên MySQL 8.0.
- [ ] **Concurrency (`SELECT ... FOR UPDATE`):** *(phải chạy trên MySQL 8.0 vì SQLite không mô phỏng row-level lock)*
  - [ ] 2 thread cùng gọi `acquire_table_lock()` trên 1 bàn trống → đúng 1 `"ACQUIRED"`, 1 `"LOCKED_BY_OTHER"`, chỉ 1 `TableSession` active.
  - [ ] 2 thread cùng gọi `submit_order()` cùng `request_id` → chỉ 1 `Order` trong DB.
  - [ ] 2 thread cùng gọi `confirm_cash_payment()` (hoặc 1 confirm + 1 `lazy_expire_if_needed`) → không lệch trạng thái `Order` và `Payment`.
  - [ ] 2 thread cùng gọi `assign_waiter_if_unassigned()` cho 1 `Order` → chỉ 1 Waiter được gán.
- [ ] **2 thiết bị thật + HTTPS:**
  - [ ] Điện thoại A quét QR PNG từ `generate_qr` → vào `/menu/`, cookie `table_session` & `device_token` có cờ `Secure`, `HttpOnly`, `SameSite=Lax` (không bị redirect loop 301).
  - [ ] Điện thoại B quét cùng QR → thấy *"Table XX Is In Use"*.
  - [ ] Luồng Cash & E-wallet (stub) thông suốt từ Customer → Kitchen → Cashier → Waiter → Customer tracker.
  - [ ] DevTools Network xác nhận `status_tracker` poll mỗi `5s` và **dừng hẳn** khi `Served` / `Cancelled` / `Rejected` hoặc sau khi Cashier bấm **Release table** (`204 + HX-Redirect: /session-expired/`).
- [ ] **CI & Rollback staging:** GitHub Actions pass; chạy thử 1 vòng `deploy.sh` + `rollback.sh`, `/healthz/` trả `200 {"status": "ok"}`.

---

## 6. Backlog Phase 2 & 3 (ngoài phạm vi MVP)

- **BL-01:** APScheduler quét nền đơn quá hạn thanh toán, dọn khóa bàn 2h, retry phân công Waiter chưa có người nhận.
- **BL-02:** `kitchen_reject` thao tác DB thật kèm lý do từ chối.
- **BL-03:** `availability*` thao tác DB thật + invalidation menu cache.
- **BL-04:** Trả task `Assigned` về `Unassigned` & reassign khi Waiter logout/bị deactivate.
- **BL-05 / BL-06 / BL-09:** CRUD Menu/Category, Staff Accounts, và Sales Reports trên DB thật (`management`).
- **BL-07:** Lưu thông tin liên hệ tùy chọn (`contact_name`, `contact_phone`, `contact_saved_at`) và job xóa sau 7 ngày.
- **BL-08:** Bộ lọc lịch sử nâng cao nhiều ngày & `history_detail` trên DB thật.
- **BL-12:** Quyết định giữ/bỏ `cart_restore` (Undo toast).
