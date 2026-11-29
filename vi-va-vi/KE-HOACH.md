# Kế hoạch: Vị và Ví trên Django

Mục tiêu: chuyển bản demo HTML "Bữa Đủ" sang **Django (backend và frontend)**, thêm các tính năng trong tài liệu "Một số tính năng cần thêm" và tích hợp AI. Giữ nguyên thuật toán đã được ban giám khảo xem.

## Nguyên tắc

1. **AI chỉ tìm và đọc, code mới tính.** Dinh dưỡng, dị ứng, ngân sách do `engine.py` tính; AI không chạm vào. Mọi kết quả AI có nguồn, có ngày và qua bước kiểm tra.
2. **Chạy được khi không có khóa AI.** Không có khóa thì dùng dữ liệu mẫu có nhãn rõ, không giả làm AI thật.
3. **Bằng chứng thay vì lời hứa.** Engine Python được đối chiếu với engine JS gốc trên 26 kịch bản; luồng chính có test.
4. **Trung thực về hoa hồng.** Công khai việc nhận hoa hồng; xếp hạng "rẻ nhất" chỉ dựa trên giá.

## Giai đoạn và trạng thái

| # | Giai đoạn | Nội dung | Trạng thái |
|---|---|---|---|
| 1 | Khung Django | Cấu hình, 9 app, tài khoản, giao diện chung, trang giới thiệu | Xong |
| 2 | Dữ liệu và engine | Danh mục vào cơ sở dữ liệu, giá có nguồn/ngày, engine Python + test đối chiếu | Xong |
| 3 | Giao diện nghiệp vụ | Lập thực đơn (thành viên, tủ lạnh, đổi/chọn món), tủ lạnh, thị trường, cộng đồng, dữ liệu và phương pháp | Xong |
| 4 | Gói và đặt mua | Free/Premium, hạn mức, đặt mua nhanh, hoa hồng, tối ưu nhiều cửa hàng, chi tiêu tháng | Xong (giỏ đối tác và thanh toán là mô phỏng) |
| 5 | Bếp ăn | 50–500 suất, đơn nhập hàng gộp, CSV, dùng thử 14 ngày | Xong |
| 6 | AI | DeepSeek chat/search/fetch, cập nhật giá, nhập công thức, hiểu nguyên liệu, giải thích, trợ lý, sàng lọc sức khỏe | Xong; đã chạy thật với DeepSeek và Tavily (27–28/11/2026), xem README |
| 7 | Hoàn thiện | Kiểm thử, README, đóng gói | Xong |
| 8 | Quản lý giá từ web | Trang admin cho nhân viên: phủ giá, làm mới theo lô, duyệt, nhập tay, nguồn và ngưỡng; lệnh `refresh_prices` đặt lịch; giá web luôn thắng giá mẫu | Xong; đã chạy với web thật (Co.opmart, WinMart, Bách Hóa Xanh), giá về hàng chờ duyệt |
| 9 | Gói và giá trong quản trị; Tavily | Gói, giá, hạn mức, gói bếp ăn, phí giao đưa vào cơ sở dữ liệu và trang quản trị; DeepSeek Search/Fetch viết lại theo tài liệu; thêm Tavily Search/Extract, chọn công cụ, dự phòng qua lại; nút tìm giá trong danh sách đi chợ | Xong; Tavily thử thật 28/11/2026: tìm đúng trang Bách Hóa Xanh, 5/6 giá lấy được qua trang danh mục dự phòng |
| 10 | Chạy thật | Quên mật khẩu qua email; HTTPS, PostgreSQL, email SMTP, `/healthz/`; Docker Compose, gunicorn, waitress, Procfile; lịch làm mới giá và sao lưu; `TRIEN-KHAI.md` | Xong; kiểm tra bằng waitress giả lập proxy, **chưa dựng thử ảnh Docker** |
| 11 | AI so sánh nhiều nơi bán | Ở tab Đi chợ chọn nơi bán, AI tìm sản phẩm liên quan và lọc sai loại, code đổi đơn giá và chọn rẻ nhất, ghi giá rẻ nhất của từng nơi vào bảng giá | Xong; thử thật 2 nguyên liệu × 3 nơi bán (xem README); Bách Hóa Xanh vẫn khó đọc giá |
| 12 | AI tự chạy sau khi lập thực đơn | Mục "AI tự so giá" ở thanh bên (mặc định bật): lập thực đơn xong AI tự tìm giá và chọn sản phẩm rẻ nhất ở các nơi bán đã chọn, kết quả ở tab Đi chợ và giữ khi tải lại; thuật toán vẫn lập thực đơn | Xong; kiểm tra bằng kiểm thử và trên trình duyệt ở chế độ mẫu |
| 13 | Sửa sau khi dùng thử như người dùng mới | Form theo hạn mức gói, thực đơn đầu không rơi vào phương án rẻ nhất, so giá chạy song song kèm tiến độ và tính theo gói thực mua, công thức không khớp nhầm và ghi nguyên liệu thiếu | Xong; đo thật: so giá 5 món × 2 nơi từ 225 giây xuống 12 giây |
| 14 | Đóng gói để giao | Gói kèm cơ sở dữ liệu thử đã dọn (không phiên đăng nhập, không tài khoản kiểm thử, đặt lại lượt dùng demo), không khóa API; `HUONG-DAN-CHAY.md` | Xong |

## Tài liệu "Một số tính năng cần thêm" → cách làm

| Mục trong tài liệu | Cách làm |
|---|---|
| 1. Kiếm tiền từ người dùng qua đặt hàng nhanh (3%–8%, 9.000–24.000đ/đơn) | Nút "Đặt mua phương án rẻ nhất", giỏ hàng đối tác, sổ hoa hồng ước tính, công khai với người dùng. Cần thỏa thuận liên kết thật với từng siêu thị để nối giỏ thật |
| 2. Kiếm tiền từ doanh nghiệp (50–500 suất/bữa, thuê theo tháng) | App Bếp ăn: thực đơn chu kỳ, đơn nhập hàng gộp, chi phí/suất, 3 mức giá theo quy mô |
| 3. Gói thành viên Premium (6 dòng so sánh) | `tiers.py`: lập thực đơn, ngân sách → chi tiêu tháng, dị ứng → nhiều thành viên, đi chợ → nhiều cửa hàng, nguyên liệu → hạn dùng nâng cao, mẫu → cá nhân hóa |

## Việc cần bạn quyết

1. Giá trị gói, hạn mức, phí giao: đã đưa vào trang quản trị, bạn chỉ cần nhập số thật.
2. Tỉ lệ hoa hồng từng siêu thị và đối tác nào sẽ ký trước.
3. Bếp ăn trường học: ai là chuyên gia dinh dưỡng duyệt thực đơn.
4. Khóa DeepSeek (bắt buộc) và Tavily (tùy chọn) trong `.env` để chạy AI thật; thử bằng `python manage.py ai_check`. Khóa đang dùng được chép từ dự án chatbot CCN nên chi phí tính vào tài khoản đó; cần khóa riêng nếu nộp bài.
5. Nơi triển khai (VPS, Vercel không phù hợp với Django). Cần thêm máy chủ chạy thật (gunicorn hoặc tương đương), HTTPS và cơ sở dữ liệu bền vững.

## Đã làm cho phần chạy thật (giai đoạn 10, 28/11/2026)

Quên mật khẩu qua email; HTTPS, HSTS, cookie Secure, chạy sau proxy; PostgreSQL qua `DATABASE_URL`, SQLite chế độ WAL; email SMTP; `/healthz/`; `Dockerfile`, `docker-compose.yml` (web, Caddy, jobs), `Procfile`, gunicorn, waitress; lịch làm mới giá và sao lưu (Docker, cron, Task Scheduler); lệnh `backup_db`, `ai_cleanup`, `seed_catalog --if-empty`; nhãn "AI thật" ghi đúng công cụ. Hướng dẫn: `TRIEN-KHAI.md`.

## Còn thiếu so với một sản phẩm chạy thật

- **Chưa chạy thử ảnh Docker** (Docker Desktop không chạy trên máy phát triển), chưa gửi email SMTP thật, chưa chạy PostgreSQL thật. Cần một lần triển khai thử trên máy chủ thật.
- Bản chạy thật cần bạn cung cấp: máy chủ, tên miền, tài khoản SMTP, khóa AI riêng. Tôi không có và không tự triển khai lên dịch vụ nào.
- Giỏ đối tác và thanh toán là mô phỏng; hoa hồng cần thỏa thuận thật với từng siêu thị.
- Giá Bách Hóa Xanh trên trang sản phẩm tải bằng JavaScript nên chỉ lấy được qua trang danh mục; mọi giá web đều cần người duyệt trước khi dùng.
