# Triển khai Vị và Ví chạy thật

Tài liệu này dẫn từng bước từ máy trắng đến một trang web chạy HTTPS có email, sao lưu và làm mới giá định kỳ.
Máy cá nhân chỉ để xem thử thì dùng `CHAY-VIVAVI.bat`, không cần đọc tài liệu này.

## Chọn cách chạy

| Cách | Khi nào dùng | Công sức |
|---|---|---|
| **1. Docker Compose** | Có một máy chủ Linux (VPS) và một tên miền. Khuyên dùng: tự lo HTTPS, migration, nạp danh mục, sao lưu, làm mới giá | Thấp |
| **2. Chạy trực tiếp** (waitress trên Windows, gunicorn trên Linux) | Không dùng được Docker, hoặc thử trong mạng nội bộ | Trung bình |
| **3. Nền tảng đám mây** (Render, Railway...) | Không muốn tự quản máy chủ. Bắt buộc dùng PostgreSQL | Thấp |

## Trước khi bắt đầu (mọi cách)

1. **Khóa bí mật Django.** Sinh một chuỗi dài ngẫu nhiên và giữ riêng:
   ```
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```
2. **Khóa AI.** `DEEPSEEK_API_KEY` (bắt buộc để AI chạy thật) và `TAVILY_API_KEY` (tùy chọn). Dùng khóa riêng của dự án, đừng dùng chung khóa của dự án khác vì chi phí tính vào tài khoản đó.
3. **Email gửi thư quên mật khẩu.** Cần một dịch vụ SMTP: Gmail (bật xác minh 2 bước rồi tạo "mật khẩu ứng dụng"), SendGrid, Mailgun... Không có thì thư chỉ in ra nhật ký máy chủ, người dùng sẽ không nhận được.
4. **Tắt `DEMO_MODE`** (mặc định đã tắt khi `DJANGO_DEBUG=0`). Chế độ này bật các nút "Dùng thử" không mật khẩu, kể cả tài khoản nhân viên duyệt giá. Chỉ bật trên bản demo mà bạn chấp nhận ai vào cũng được (xem mục "Bản demo công khai").

## Cách 1: Docker Compose

**Cần:** máy chủ Linux có Docker và Docker Compose, tên miền có bản ghi A trỏ về IP máy chủ, mở cổng 80 và 443 (Caddy dùng cổng 80 để xin chứng chỉ Let's Encrypt).

```bash
git clone <địa chỉ kho mã> vivavi && cd vivavi        # hoặc giải nén zip rồi cd vào thư mục
cp .env.example .env
```

Sửa `.env`, bỏ dấu `#` và điền các dòng sau:

```
DJANGO_SECRET_KEY=<chuỗi vừa sinh>
DEEPSEEK_API_KEY=<khóa>
TAVILY_API_KEY=<khóa, có thể bỏ trống>
DOMAIN=vivavi.ten-mien-cua-ban.vn
DJANGO_SUPERUSER_USERNAME=admin
DJANGO_SUPERUSER_EMAIL=ban@ten-mien-cua-ban.vn
DJANGO_SUPERUSER_PASSWORD=<mật khẩu dài, chỉ dùng cho lần chạy đầu>
EMAIL_HOST=smtp.gmail.com
EMAIL_HOST_USER=ban@gmail.com
EMAIL_HOST_PASSWORD=<mật khẩu ứng dụng>
DEFAULT_FROM_EMAIL=Vị và Ví <ban@gmail.com>
```

Dòng `DJANGO_DEBUG=1` có sẵn trong `.env.example` không cần sửa: `docker-compose.yml` luôn ghi đè thành `0`.

```bash
docker compose up -d --build
docker compose ps                                       # web phải ở trạng thái healthy
docker compose logs -f web                              # xem nhật ký, Ctrl+C để thoát
```

Lần chạy đầu tự: áp migration, nạp danh mục mẫu (62 nguyên liệu, 61 món), tạo tài khoản quản trị. Sau đó:

1. Mở `https://<DOMAIN>`, đăng nhập `https://<DOMAIN>/quan-tri/` bằng tài khoản vừa tạo.
2. **Xóa dòng `DJANGO_SUPERUSER_PASSWORD` khỏi `.env`** rồi `docker compose up -d` (không cần dựng lại).
3. Thử AI: `docker compose exec web python manage.py ai_check`
4. Thử email: `docker compose exec web python manage.py sendtestemail ban@gmail.com`
5. Vào **Quản lý giá → Gói và hạn mức**, nhập giá gói, hạn mức, phí giao thật.

Thử trên máy mình (không có tên miền): không đặt `DOMAIN`, mở `https://localhost`. Trình duyệt cảnh báo chứng chỉ nội bộ của Caddy, chọn tiếp tục.

**Dịch vụ `jobs`** chạy cùng: mỗi `PRICE_REFRESH_HOURS` giờ (mặc định 24) làm mới giá từ web nếu có khóa AI (giá vào hàng chờ duyệt) rồi sao lưu SQLite vào `/data/backups`, giữ `BACKUP_KEEP` bản (mặc định 14).

## Cách 2: Chạy trực tiếp

### Windows (waitress)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-prod.txt
```

Đặt biến môi trường trong cửa sổ PowerShell sẽ chạy máy chủ (hoặc ghi vào `.env`):

```powershell
$env:DJANGO_DEBUG = "0"
$env:DJANGO_SECRET_KEY = "<chuỗi vừa sinh>"
$env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1,ten-mien-hoac-ip"
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_catalog --if-empty
.venv\Scripts\python manage.py collectstatic --noinput
.venv\Scripts\python manage.py createsuperuser
```

Hai cách chạy, tùy bạn có HTTPS hay không:

- **Thử trong mạng nội bộ (HTTP thường).** Chỉ dùng cho thử nghiệm, không đưa ra internet:
  ```powershell
  $env:DJANGO_HTTPS = "0"
  .venv\Scripts\python -m waitress --listen=0.0.0.0:8000 config.wsgi:application
  ```
- **Có HTTPS qua một proxy trên cùng máy** (Caddy cho Windows, IIS, Cloudflare Tunnel...). Proxy giữ chứng chỉ, chuyển yêu cầu về cổng 8000 và gửi tiêu đề `X-Forwarded-Proto: https`:
  ```powershell
  $env:DJANGO_BEHIND_PROXY = "1"
  $env:DJANGO_CSRF_TRUSTED_ORIGINS = "https://ten-mien-cua-ban"
  .venv\Scripts\python -m waitress --listen=127.0.0.1:8000 --trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-proto --clear-untrusted-proxy-headers config.wsgi:application
  ```
  Thiếu ba tham số `--trusted-proxy...` thì waitress bỏ tiêu đề của proxy và web chuyển hướng HTTPS mãi không dừng.

Lịch làm mới giá và sao lưu hằng ngày: `powershell -ExecutionPolicy Bypass -File deploy\schedule-refresh.ps1 -Time 06:00` (tạo hai tác vụ trong Task Scheduler; máy phải bật đúng giờ).

### Linux (gunicorn)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-prod.txt
export DJANGO_DEBUG=0 DJANGO_SECRET_KEY=... DJANGO_ALLOWED_HOSTS=ten-mien DJANGO_BEHIND_PROXY=1
.venv/bin/python manage.py migrate && .venv/bin/python manage.py seed_catalog --if-empty
.venv/bin/python manage.py collectstatic --noinput && .venv/bin/python manage.py createsuperuser
.venv/bin/gunicorn config.wsgi:application -c gunicorn.conf.py
```

Đặt nginx trước gunicorn, nhớ chuyển tiêu đề giao thức:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
}
```

Muốn chạy nền và tự khởi động lại, bọc lệnh gunicorn trong một dịch vụ systemd. Lịch làm mới giá và sao lưu mẫu nằm ở `deploy/cron.example`.

## Cách 3: Nền tảng đám mây

`Procfile` đã có sẵn. Trên Render, Railway và các dịch vụ tương tự:

- Lệnh dựng: `pip install -r requirements-prod.txt && python manage.py collectstatic --noinput`
- Lệnh chạy: lấy từ `Procfile` (đã gồm migration, nạp danh mục, gunicorn)
- Biến môi trường: `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_BEHIND_PROXY=1`, khóa AI, email
- **Phải dùng PostgreSQL** (`DATABASE_URL=postgres://...`): ổ đĩa của các nền tảng này bị xóa mỗi lần triển khai lại nên SQLite sẽ mất dữ liệu
- Làm mới giá định kỳ: tạo một cron job của nền tảng chạy `python manage.py refresh_prices --scope stale --limit 30 --mode review`

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DJANGO_DEBUG` | `1` | `0` khi chạy thật. Tắt thì bắt buộc có `DJANGO_SECRET_KEY` |
| `DJANGO_SECRET_KEY` | | Chuỗi bí mật dài ngẫu nhiên |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Tên miền được phục vụ, cách nhau dấu phẩy. Sai thì web trả lỗi 400 |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | | `https://ten-mien`. Thiếu thì đăng nhập báo lỗi 403 |
| `DJANGO_HTTPS` | `1` khi `DEBUG=0` | Chuyển hướng sang HTTPS, cookie Secure, HSTS 1 năm |
| `DJANGO_BEHIND_PROXY` | `0` | `1` khi đứng sau proxy lo HTTPS (tin `X-Forwarded-Proto`) |
| `DJANGO_HSTS_SECONDS`, `DJANGO_HSTS_SUBDOMAINS` | `31536000`, `0` | Chỉnh HSTS. Bật `DJANGO_HSTS_SUBDOMAINS` chỉ khi mọi tên miền con đều chạy HTTPS |
| `DEMO_MODE` | `= DEBUG` | Nút "Dùng thử" không mật khẩu |
| `DJANGO_DB_PATH` | `db.sqlite3` | Đường dẫn tệp SQLite |
| `DATABASE_URL` | | `postgres://người-dùng:mật-khẩu@máy:5432/tên`. Có biến này thì bỏ qua SQLite |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` | in thư ra nhật ký | Gửi thư thật qua SMTP |
| `DEEPSEEK_API_KEY`, `TAVILY_API_KEY` | | Khóa AI, xem `.env.example` |
| `DOMAIN` | `localhost` | Chỉ cho Docker Compose: tên miền để Caddy xin chứng chỉ |
| `DJANGO_SUPERUSER_USERNAME`, `_EMAIL`, `_PASSWORD` | | Tự tạo tài khoản quản trị khi khởi động (Docker, Procfile) |
| `PRICE_REFRESH_HOURS`, `PRICE_REFRESH_LIMIT`, `BACKUP_KEEP` | `24`, `30`, `14` | Dịch vụ `jobs` của Docker Compose |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT` | tự tính, `4`, `90` | Chỉnh gunicorn |

## Sao lưu và khôi phục

- Sao lưu SQLite khi web đang chạy: `python manage.py backup_db --keep 14` (Docker: `docker compose exec web python manage.py backup_db`). Bản sao nằm trong `backups/` cạnh tệp cơ sở dữ liệu. Chép các bản này ra ngoài máy chủ định kỳ, vì bản sao cùng ổ đĩa không cứu được khi mất ổ.
- PostgreSQL: `pg_dump "$DATABASE_URL" -Fc -f vivavi.dump`, khôi phục bằng `pg_restore`.
- Khôi phục SQLite: dừng web, chép bản sao lưu đè lên tệp cơ sở dữ liệu (xóa tệp `-wal` và `-shm` cũ nếu có), chạy lại web.

## Cập nhật phiên bản

Docker: lấy mã mới rồi `docker compose up -d --build`. Migration tự chạy khi khởi động. Nên `backup_db` trước khi cập nhật.
Chạy trực tiếp: `pip install -r requirements-prod.txt`, `manage.py migrate`, `manage.py collectstatic --noinput`, khởi động lại tiến trình.

## Bản demo công khai (cuộc thi)

Muốn ban giám khảo bấm "Dùng thử" mà không cần đăng ký: đặt `DEMO_MODE=1` rồi chạy `python manage.py seed_demo` (Docker: `docker compose exec web python manage.py seed_demo`).
**Cảnh báo:** khi đó bất kỳ ai vào trang đăng nhập cũng bấm vào được tài khoản **nhân viên** (duyệt giá, sửa gói) mà không cần mật khẩu. Chỉ bật trên bản demo không chứa dữ liệu thật, và tắt ngay sau cuộc thi. Hoặc xóa nút nhân viên bằng cách bỏ `admin` khỏi `DEMO_ACCOUNTS` trong `apps/accounts/views.py`.

## Sự cố thường gặp

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| Lỗi 400 "Bad Request" | Tên miền chưa có trong `DJANGO_ALLOWED_HOSTS` |
| Đăng nhập báo 403 CSRF | Thiếu `DJANGO_CSRF_TRUSTED_ORIGINS=https://ten-mien` |
| Trình duyệt báo "chuyển hướng quá nhiều lần" | Đứng sau proxy nhưng thiếu `DJANGO_BEHIND_PROXY=1`, hoặc proxy không gửi `X-Forwarded-Proto` (với waitress còn thiếu `--trusted-proxy...`) |
| Container web thoát ngay, nhật ký ghi "Đặt DJANGO_SECRET_KEY" | Chưa điền `DJANGO_SECRET_KEY` trong `.env` |
| Người dùng không nhận thư quên mật khẩu | Chưa đặt `EMAIL_HOST` (thư chỉ in ra nhật ký), sai mật khẩu ứng dụng, hoặc thư vào mục rác. Thử `sendtestemail` |
| Việc AI "đang chạy" mãi | Máy chủ khởi động lại giữa chừng. `python manage.py ai_cleanup --minutes 0`. Việc nền mới cũng tự dọn các việc quá 20 phút |
| Trang không có CSS | Chưa chạy `collectstatic` (Docker đã tự chạy khi dựng ảnh) |
| `database is locked` | Nhiều tiến trình ghi SQLite cùng lúc. Giảm `WEB_CONCURRENCY` hoặc chuyển sang PostgreSQL |

## Đã kiểm tra gì, chưa kiểm tra gì

Đã kiểm tra thật:
- Toàn bộ bài kiểm thử tự động, gồm quên mật khẩu, kiểm tra sức khỏe `/healthz/`, chuyển hướng HTTPS, đọc `DATABASE_URL`, sao lưu SQLite, dọn việc bỏ dở, nạp danh mục `--if-empty`.
- Chạy kiểu máy chủ thật trên Windows (`DJANGO_DEBUG=0`, waitress, mô phỏng proxy bằng tiêu đề `X-Forwarded-Proto`): `check --deploy` chỉ còn hai cảnh báo chủ ý (HSTS cho tên miền con và danh sách preload), HTTP thường bị chuyển sang HTTPS trừ `/healthz/`, tệp tĩnh phục vụ qua whitenoise, cookie có `Secure`, tiêu đề HSTS và X-Frame-Options đúng, tên miền lạ bị chặn, nút "Dùng thử" tắt khi không bật `DEMO_MODE`, tạo tài khoản quản trị từ biến môi trường, sao lưu ghi được bản sao đọc lại.
- Cú pháp `docker-compose.yml` (`docker compose config`), các tệp `.sh` (`sh -n`) và `schedule-refresh.ps1` (bộ phân tích PowerShell).

**Chưa kiểm tra được trên máy này:**
- Dựng ảnh Docker và chạy `docker compose up`: Docker Desktop chưa chạy nên `Dockerfile`, gunicorn và Caddy chưa được chạy thật. Hãy chạy `docker compose up -d --build` và xem `docker compose ps` trước khi dựa vào.
- Gửi email qua SMTP thật (chỉ kiểm tra bằng hộp thư giả của bộ kiểm thử).
- PostgreSQL thật (đã kiểm tra cách đọc `DATABASE_URL` và cài được `psycopg`, chưa chạy migration trên PostgreSQL).
- Xin chứng chỉ Let's Encrypt thật và chạy dưới tải nhiều người dùng.
