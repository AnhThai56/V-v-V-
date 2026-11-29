# Vị và Ví (bản Django)

Web lập thực đơn theo ngân sách, dị ứng, nguyên liệu sẵn có và dinh dưỡng; AI tìm giá và công thức trên web có trích nguồn; đặt mua nhanh ở nơi rẻ nhất; gói Miễn phí / Premium; bếp ăn 50–500 suất cho doanh nghiệp.
Làm tiếp từ bản demo HTML "Bữa Đủ": giữ nguyên thuật toán (đã chuyển sang Python và kiểm thử đối chiếu), thêm tài khoản, cơ sở dữ liệu, gói dịch vụ, mô hình kinh doanh trong tài liệu "Một số tính năng cần thêm" và các tích hợp AI.

**Hướng dẫn chạy từng bước (Windows bấm đúp, dòng lệnh, bật AI thật, lỗi thường gặp): `HUONG-DAN-CHAY.md`.**

## Chạy thử

**Windows (cách nhanh):** giải nén vào thư mục có đường dẫn ngắn (ví dụ `C:\vivavi`), bấm đúp `CHAY-VIVAVI.bat`. Lần đầu mất vài phút để cài thư viện, sau đó tự mở http://localhost:8000.

**Thủ công (mọi hệ điều hành, cần Python 3.11+):**
```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Linux/macOS: .venv/bin/python
.venv/Scripts/python manage.py migrate
.venv/Scripts/python manage.py seed_catalog      # 62 nguyên liệu, 61 món, 4 nhà bán, 248 báo giá mô phỏng
.venv/Scripts/python manage.py seed_demo         # 3 tài khoản dùng thử + dữ liệu mẫu
.venv/Scripts/python manage.py runserver 8000
```
Trang đăng nhập có 3 nút **Dùng thử** (không cần mật khẩu, chỉ khi `DEMO_MODE` bật): gói Miễn phí, gói Premium, Bếp ăn. Muốn tài khoản quản trị (đổi giá, duyệt món, xem hoa hồng): `python manage.py createsuperuser`, vào `/quan-tri/`.

## Bật AI thật (DeepSeek, thêm Tavily nếu muốn)

Không có khóa thì mọi tính năng AI chạy bằng **dữ liệu mẫu có nhãn rõ** ("Dữ liệu mẫu · chưa có khóa AI"), không giả làm kết quả thật.
1. Sao chép `.env.example` thành `.env`, điền `DEEPSEEK_API_KEY=...` (bắt buộc, vì DeepSeek là mô hình trích xuất) và, nếu muốn tìm kiếm tốt hơn, `TAVILY_API_KEY=...`. Không dán khóa vào chat, không commit `.env`.
   Đã có khóa ở dự án khác trên máy: `python tools/copy_ai_keys.py "đường-dẫn/.env-nguồn"` chép khóa DeepSeek và Tavily sang `.env` mà không in khóa ra (thêm `--deepseek` hoặc `--tavily` để chỉ chép một khóa). Chi phí và hạn mức tính vào tài khoản của dự án nguồn.
2. Chạy `python manage.py ai_check` để thử DeepSeek chat/Search/Fetch và Tavily Search/Extract, xem dạng trả về thật và số credit đã dùng.
3. Chọn công cụ tìm và đọc trang ở **Quản lý giá → Nguồn và cài đặt**: *Tự động* (Tavily trước nếu có khóa, DeepSeek dự phòng), *Chỉ Tavily* hoặc *Chỉ DeepSeek*. Công cụ nào báo sai khóa hoặc hết hạn mức bị loại cho cả lượt, công cụ còn lại làm tiếp.

Cách gọi viết theo tài liệu chính thức. DeepSeek: model mặc định `deepseek-flash`, tắt chế độ suy nghĩ khi trích xuất, chế độ JSON có thử lại khi nội dung rỗng, Search `/v1/tools/search` (tham số `count`, `ori_question`, toán tử `site:`) và Fetch `/v1/tools/fetch`; lỗi 402 là hết số dư, 429 và 5xx chờ rồi thử lại, 403/404 của Fetch chỉ bỏ trang đó; Search và Fetch 0,75 USD mỗi 1.000 lần thành công. Tavily: `/search` với `include_domains` (giới hạn đúng tên miền nhà bán) và `/extract` (Markdown); lỗi 401, 429 (đợi theo `Retry-After`), 432, 433; Search 1 credit, 5 trang đọc được 1 credit, 0,008 USD mỗi credit (gói Free 1.000 credit mỗi tháng). Số liệu giá lấy từ trang tài liệu của hai bên tại thời điểm viết; kiểm tra lại khi giá đổi. Chi phí ước tính của từng lượt hiện ngay trên màn hình.

**Kết quả thử thật với khóa DeepSeek (27/11/2026):** chat và Search chạy; với Co.opmart và WinMart, Search trả về đúng trang sản phẩm và Fetch đọc được giá (6 giá thử đều đúng loại hàng, ghi kèm đường dẫn). Với Bách Hóa Xanh, chỉ mục của DeepSeek Search hiện chỉ có bài viết (`/kinh-nghiem-hay/...`, có bài ghi giá năm 2024), không có trang sản phẩm. Đường ống vì thế **bỏ trang bài viết**, ưu tiên trang khớp tên sản phẩm, để mô hình báo "không phải trang sản phẩm" hoặc "khác loại" (ví dụ ba rọi bò khi cần ba rọi heo), đưa giá có ghi ngày cũ (quá 45 ngày) vào hàng chờ xác nhận, và báo rõ "chỉ có bài viết" thay vì dùng nhầm.

**Kết quả thử thật với Tavily (28/11/2026):** Search trên đúng tên miền trả về trang sản phẩm và danh mục của Bách Hóa Xanh (DeepSeek Search thì chỉ có bài viết). Nhưng giá trên trang sản phẩm Bách Hóa Xanh thường tải bằng JavaScript hoặc theo cửa hàng nên cả Tavily Extract lẫn DeepSeek Fetch hay báo 404 hoặc đọc ra trang không có giá. Đường ống vì thế: (1) bỏ qua ngay trang không có chỗ nào giống giá, không tốn lượt gọi mô hình; (2) trang không đọc được không tính vào giới hạn 3 trang đã đọc (tối đa 8 đường dẫn mỗi mục); (3) khi trang sản phẩm không có giá thì thử trang danh mục cùng nhóm hàng, giá lấy từ trang danh sách luôn vào hàng chờ xác nhận. Thử 6 mặt hàng Bách Hóa Xanh: 5 giá lấy được (một mục, sườn non heo, không có giá nào đọc được), tất cả để chờ xác nhận. Vài giá khớp hàng hơi khác loại (thịt bò thăn lấy đầu thăn ngoại bò Úc 540.000đ/kg, rau muống lấy loại hạt baby). Vì vậy nên để chế độ **chờ duyệt** và xem từng giá ở **Chờ duyệt** trước khi dùng; dải lệch cho phép so với giá tham chiếu (mặc định 0,35 đến 3 lần) chỉnh được ở **Nguồn và cài đặt**.

| Tích hợp AI | Việc AI làm | Kiểm tra trước khi dùng | Khi không có khóa |
|---|---|---|---|
| Cập nhật giá từ web (nhân viên làm theo lô, người dùng làm cho danh sách đi chợ của mình) | Search + Fetch/Extract trang nhà bán, trích giá | Số giá phải có trong trang đã đọc; đổi đúng đơn vị; lệch ngoài 0,35–3 lần giá tham chiếu thì chờ xác nhận | Giá mẫu, gắn nhãn "mẫu" |
| **So sánh sản phẩm ở nhiều nơi bán, chọn rẻ nhất** (**tự chạy nền ngay sau khi lập thực đơn**, mặc định bật ở mục "AI tự so giá" của thanh bên trái; cũng bấm tay được ở tab Đi chợ) | Người dùng chọn các nơi bán (Bách Hóa Xanh, Co.opmart, WinMart, nguồn riêng). AI tìm nhiều sản phẩm liên quan (nhiều nhãn hiệu, quy cách) cho các món đắt nhất, đọc từng trang, rồi **lọc bỏ sản phẩm sai loại** (khác loài, tẩm ướp, combo, hàng khác phân khúc) | Số giá phải có trong trang đã đọc; **code** đổi về đơn giá (đồng/kg, đồng/quả), loại giá lệch ngoài khoảng tham chiếu, đánh dấu "nghi sai đơn vị" khi một giá thấp hẳn so với các sản phẩm còn lại, rồi **code chọn rẻ nhất** (mô hình không được chọn). Gói Miễn phí: 5 món và 2 nơi bán mỗi lần; Premium: 10 món và 4 nơi. Mỗi lần tính 1 lượt AI. Giá rẻ nhất của từng nơi có thể ghi vào bảng giá (nhân viên áp dụng thẳng, người dùng gửi chờ duyệt) | Sản phẩm mẫu ghi nhãn "mẫu", mô phỏng cả bước AI lọc |
| Lấy món và công thức | Search + Fetch, trích công thức 1 khẩu phần | Mọi nguyên liệu chính phải khớp danh mục; vào trạng thái **chờ duyệt**, engine chỉ dùng món đã duyệt | 1 công thức mẫu |
| Hiểu nguyên liệu gõ tay | Hiểu đoạn mà bộ luật không nhận ra | Chỉ nhận id có trong danh mục, số lượng > 0 | Chỉ dùng bộ luật |
| Giải thích thực đơn | Diễn đạt lại các ý do hệ thống tính | Câu có số lạ bị loại, quay về bản sinh từ luật | Bản sinh từ luật |
| Trợ lý hỏi đáp (Premium) | Tìm web, trả lời kèm nguồn | Chỉ trích URL đã thật sự đọc; câu hỏi sức khỏe bị chặn bằng luật và chuyển bác sĩ | Trả lời từ bảng hạn dùng, giá, thực đơn của hệ thống |
| Sàng lọc sức khỏe | (luật) mang thai, cho con bú, bệnh mạn tính, dị ứng nặng, trẻ em... | Luôn chạy, không phụ thuộc AI | Như trên |

AI **không** tính dinh dưỡng, dị ứng hay ngân sách. Các phần đó do `apps/planner/engine.py` làm, cùng đầu vào cho cùng kết quả. Không gửi tên, tuổi, cân nặng hay địa chỉ người dùng cho dịch vụ AI.

**Khi nào AI chạy:** bấm "Lập thực đơn" thì thuật toán lập thực đơn trước (không gọi AI, không đổi món hay dinh dưỡng); nếu mục "AI tự so giá" ở thanh bên đang tick (mặc định) thì ngay sau đó AI tự chạy nền, tính 1 lượt AI, kết quả hiện ở tab Đi chợ khi xong và còn nguyên khi tải lại trang. Các việc AI khác (giải thích thực đơn, trợ lý, nhập công thức) vẫn chạy khi người dùng bấm.

**Sửa sau khi dùng thử như người dùng mới (29/11/2026):** tự đăng ký tài khoản Miễn phí rồi dùng từ đầu đến cuối bằng AI thật. Đã sửa: (1) lần lập đầu bị chặn vì form mặc định 2 người trong khi gói Miễn phí chỉ 1; (2) thực đơn đầu tiên rơi vào "thực đơn rẻ nhất" (4 món lặp, thiếu đạm) dù còn dư 45% ngân sách, nay thử thêm hạt giống và lấy phương án đa dạng; (3) so giá 5 món ở 2 nơi bán mất 225 giây và không báo tiến độ, nay chạy song song còn 12 đến 40 giây, có thanh tiến độ, bấm lại khi đang chạy thì không chạy trùng, ô tìm giá cũ trùng chức năng đã gỡ; (4) "rẻ nhất" nay là số tiền thật phải trả theo gói (mua dầu 1 lít mà chai 2 lít thì tính 106.900đ, ghi rõ dư 1 lít) thay vì đơn giá; (5) công thức không còn bị khớp nhầm do bỏ dấu, rau quả phụ không làm hỏng cả món, nguyên liệu chính còn thiếu được ghi lại ở trang quản trị ("nguyên liệu còn thiếu") để bổ sung theo nhu cầu thật.

**Kết quả thử thật so sánh nhiều nơi bán (28/11/2026):** 2 nguyên liệu (ba rọi heo, trứng gà) × 3 nơi bán: 6 lần tìm, 25 trang đọc, chi phí ước tính không quá 0,10 USD mỗi lần chạy. Trứng gà: 7 sản phẩm, AI loại 3 (hai hộp trứng gà ta quê cao cấp và một hộp 4 quả có đơn giá cao bất thường), rẻ nhất 2.800đ/quả ở Bách Hóa Xanh. Ba rọi heo: có sản phẩm ở Co.opmart và WinMart, **Bách Hóa Xanh không có giá đọc được** (giá tải bằng JavaScript), nên "rẻ nhất" chỉ tính trong các nơi đọc được: 203.000đ/kg (Co.opmart, Vissan). Giá mẫu của ba rọi trong bảng giá (140.500đ/kg) thấp hơn giá thật đọc được ở Co.opmart và WinMart (203.000 đến 226.900đ/kg), nên giỏ tìm được đắt hơn bảng giá mẫu; giao diện ghi rõ "đắt hơn" trong trường hợp này. Hai bài học đã đưa vào mã: (1) Tavily Extract chỉ lấy được chân trang của Co.opmart trong khi DeepSeek Fetch lấy đủ khối giá, nên khi công cụ đầu không thấy sản phẩm thì đọc lại bằng công cụ kia và nhớ công cụ đó cho tên miền; (2) một trang Co.opmart ghi "74.000 ₫" cho "Thịt ba rọi heo kg" với ô đơn vị trống, trong khi các sản phẩm khác 203.000 đến 226.900đ/kg, nên giá thấp bất thường bị đánh dấu "nghi sai đơn vị" và không được chọn làm rẻ nhất (đã kiểm tra lại trên dữ liệu thật). Vẫn cần người xem lại link nguồn trước khi dựa vào một giá.

## Triển khai chạy thật

Hướng dẫn từng bước (Docker Compose, Windows, Linux, nền tảng đám mây, biến môi trường, sao lưu, sự cố thường gặp) nằm ở **`TRIEN-KHAI.md`**. Tóm tắt:

```bash
cp .env.example .env     # điền DJANGO_SECRET_KEY, khóa AI, DOMAIN, email, tài khoản quản trị (các dòng đang để dạng chú thích)
docker compose up -d --build
```

- Có sẵn: `Dockerfile` (gunicorn, whitenoise), `docker-compose.yml` (web, Caddy tự lấy HTTPS, dịch vụ `jobs` làm mới giá và sao lưu định kỳ), `Procfile`, `gunicorn.conf.py`, `requirements-prod.txt` (gunicorn, waitress, psycopg), `deploy/` (khởi động, Caddyfile, lịch cron và Task Scheduler).
- Cấu hình chạy thật trong `config/settings.py`: HTTPS, HSTS, cookie Secure, sau proxy, SQLite chế độ WAL hoặc PostgreSQL qua `DATABASE_URL`, email SMTP, nhật ký ra console, kiểm tra sức khỏe `/healthz/`.
- Quên mật khẩu qua email (`/quen-mat-khau/`): liên kết có hiệu lực 2 giờ, mỗi email tối đa 3 thư mỗi giờ, không lộ email nào có tài khoản.
- Lệnh vận hành: `backup_db` (sao lưu SQLite khi đang chạy), `ai_cleanup` (dọn việc AI bị bỏ dở), `seed_catalog --if-empty` (không đè chỉnh sửa ở trang quản trị).
- **Chưa dựng thử ảnh Docker trên máy phát triển** (Docker Desktop chưa chạy); phần chạy thật đã kiểm tra bằng waitress giả lập proxy, xem mục cuối của `TRIEN-KHAI.md`.

## Quản lý giá lấy từ web (dành cho nhân viên)

Trang **Quản lý giá** (`/quan-ly-gia/`, tài khoản `is_staff`; nút "Dùng thử Quản trị giá" trên trang đăng nhập khi `DEMO_MODE` bật):
- **Tổng quan**: bảng nguyên liệu × nơi bán, mỗi ô có giá, tuổi giá, loại nguồn (chấm xanh = có nguồn web, chấm vàng = giá mẫu), cảnh báo quá hạn; lọc theo thiếu giá, giá mẫu, quá hạn, chờ duyệt.
- **Làm mới giá**: chọn phạm vi (còn là giá mẫu / cả quá hạn / tất cả), nơi bán, số mục, cách ghi (tự áp dụng giá hợp lệ / đưa hết vào hàng chờ duyệt / chỉ xem). Việc chạy nền, có thanh tiến độ.
- **Chờ duyệt**: giá AI lệch xa giá tham chiếu (hoặc ghi ở chế độ chờ duyệt) để nhân viên duyệt hay từ chối hàng loạt; lưu người duyệt và giờ duyệt.
- **Từng nguyên liệu**: giá đang dùng ở mỗi nơi, lịch sử mọi báo giá (nguồn, người duyệt), biểu đồ, **nhập giá tay** (ví dụ giá chợ truyền thống).
- **Nguồn và cài đặt**: tên miền, giao online, hoa hồng, thêm nhà bán mới; ngưỡng kiểm tra giá (mặc định 0,35 đến 3 lần giá tham chiếu), số ngày coi là quá hạn, giới hạn số lần gọi mỗi lượt, tự áp dụng hay chờ duyệt.
- **Tự động theo lịch**: `python manage.py refresh_prices --scope stale --limit 30` (đặt bằng Task Scheduler hoặc cron). Không có khóa AI thì lệnh dừng, không ghi giá mẫu giả làm giá web.

Quy tắc dùng giá: engine dùng báo giá "ok" mới nhất của từng cặp, **giá web (AI hoặc nhập tay) luôn được ưu tiên hơn giá mẫu** dù giá mẫu có ngày mới hơn. Giá chờ duyệt hoặc bị từ chối không bao giờ được dùng. Mỗi giá AI phải xuất hiện trong trang đã đọc và đúng tên miền đã chọn. Mọi báo giá cũng xem được trong trang admin Django (`/quan-tri/`).

## Mô hình kinh doanh trong tài liệu

1. **Đặt mua phương án rẻ nhất** (`apps/shopping`): chuyển cả danh sách đi chợ sang giỏ hàng nhà bán online rẻ nhất; Premium có thêm tối ưu chia nhiều cửa hàng (thử mọi tập nhà bán, tính cả phí giao). Hoa hồng ước tính = tỉ lệ × tiền hàng (3–8%, đặt từng nhà bán trong trang quản trị), chỉ chắc chắn khi đối tác xác nhận đơn; xem tại `/van-hanh/hoa-hong/` (nhân viên). Xếp hạng "rẻ nhất" chỉ dựa trên giá, hoa hồng không tham gia; trang web có công khai điều này.
2. **Bếp ăn doanh nghiệp** (`apps/kitchens`): 50–500 suất/bữa, năng lượng mỗi suất do bếp trưởng đặt (không dùng Mifflin cá nhân), đơn nhập hàng gộp theo nhà cung cấp rẻ nhất (xuất CSV), dùng thử 14 ngày. Trường học cần chuyên gia dinh dưỡng duyệt.
3. **Miễn phí / Premium** (`apps/accounts/tiers.py`): bảng quyền lợi tương ứng từng dòng của bảng so sánh trong tài liệu. Sửa số liệu tại đó.

## Các giả định cần bạn xác nhận (sửa được, không phải cam kết)

- Hạn mức gói Miễn phí: 5 thực đơn/tháng, tối đa 3 ngày, **1 thành viên**, 25 nguyên liệu, 3 lượt AI/ngày. Premium: 300 thực đơn/tháng, 7 ngày, 8 thành viên, 60 lượt AI/ngày.
- **Gói, giá, hạn mức, gói bếp ăn, phí giao, số ngày dùng thử nằm trong cơ sở dữ liệu**, nhân viên sửa ở **Quản lý giá → Gói và hạn mức** (hoặc `/quan-tri/`), có hiệu lực ngay, không cần sửa code. Số trong `apps/accounts/tiers.py` chỉ là mặc định cho cài mới.
- Giá: Premium 49.000đ/tháng; bếp ăn 990.000 / 2.490.000 / 4.990.000đ/tháng theo quy mô. **Thanh toán là mô phỏng**, không trừ tiền thật.
- Hoa hồng: Bách Hóa Xanh 5%, Co.opmart 4%, WinMart 6%, chợ 0% (giả định để demo). Giỏ hàng đối tác là trang mô phỏng: chưa có API/thỏa thuận đối tác thật, nên bước nối giỏ thật cần ký chương trình liên kết với từng siêu thị.
- Phí giao: miễn phí từ 300.000đ, dưới đó 15.000đ (giả định).
- Mock còn lại: giá seed, tin thị trường, bài đăng và người trả lời trong cộng đồng, giỏ hàng đối tác.

## Kiểm thử

```bash
python manage.py test apps       # 171 bài
```
- `apps/planner/tests/test_first_run`: người dùng mới gói Miễn phí không bị chặn ở lần lập đầu (form điền sẵn đúng hạn mức), thực đơn đầu tiên không rơi vào "thực đơn rẻ nhất" khi ngân sách còn dư, ngân sách thật sự sát thì không phí công thử thêm.
- `apps/ai/tests/test_compare_v2`: so giá chạy song song và lưu tiến độ, tính tiền theo gói thực mua (chai 2 lít, làm tròn lên số gói, hàng bán theo cân không làm tròn, đơn vị chứa mơ hồ không đoán), không thử lại công cụ đọc trang đã báo lỗi 2 lần, bấm lại khi đang chạy thì không chạy trùng, ô tìm giá cũ đã gỡ.
- `apps/ai/tests/test_recipe_missing`: nhập công thức không còn khớp nhầm do bỏ dấu (đậu bắp thành dầu ăn, me chua thành mè), rau quả phụ không làm hỏng cả món, nguyên liệu chính thiếu thì ghi lại cho quản trị.
- `apps/planner/tests/test_auto_ai`: AI tự chạy sau khi lập thực đơn (bỏ tick thì không chạy và không tốn lượt, thực đơn y hệt có hay không có AI, giới hạn theo gói, hết lượt thì báo lý do mà thực đơn vẫn hiện, không chạy khi thực đơn bị từ chối hoặc ngân sách thiếu, kết quả còn nguyên khi tải lại trang và chỉ thấy của mình, việc bị bỏ dở không quay mãi).
- `apps/ai/tests/test_compare`: so sánh nhiều nơi bán với nhà cung cấp AI giả (AI lọc sai loại, code chọn rẻ nhất, bỏ qua số mô hình bịa, giá thấp bất thường không được chọn, AI lọc lỗi thì giữ hết và chờ xác nhận, hết số dư dừng nhưng giữ kết quả đã có, giới hạn gói Free và Premium, đọc lại bằng công cụ còn lại và nhớ công cụ đó theo tên miền).
- `apps/accounts/tests`: quên mật khẩu qua email (luồng đầy đủ, liên kết dùng một lần, không lộ email nào có tài khoản, tài khoản dùng thử không nhận thư, giới hạn 3 thư mỗi giờ).
- `apps/web/tests`: `/healthz/`, chuyển hướng HTTPS trừ kiểm tra sức khỏe, `DATABASE_URL`, việc AI bị bỏ dở, `seed_catalog --if-empty` không đè chỉnh sửa, sao lưu SQLite.
- `test_engine_parity`: engine Python khớp engine JS gốc ở 26 kịch bản (từ chối, ngân sách không đủ, dữ liệu chưa đủ, đổi món, chọn món tay, hạt giống khác nhau).
- `test_catalog_db`: danh mục đọc từ cơ sở dữ liệu cho cùng thực đơn như file seed; báo giá AI chỉ được dùng khi `ok` và mới nhất.
- `apps/ai/tests`: DeepSeek và Tavily theo hợp đồng HTTP trong tài liệu (tham số, mã lỗi, thử lại, tính credit), bộ ghép Hybrid (dự phòng giữa hai công cụ, loại công cụ hết hạn mức), thứ tự công cụ.
- `apps/catalog/tests/test_pricing_engines`: đường ống lấy giá chạy thật qua Tavily và DeepSeek với mạng giả lập, ô nhập số không bị dấu phẩy thập phân.
- `apps/catalog/tests/test_plans_admin`: sửa gói, giá, hạn mức, gói bếp ăn, phí giao có hiệu lực ngay.
- `apps/catalog/tests/test_pricing`: quyền nhân viên, bảng phủ giá, chọn mục làm mới, đường ống lấy giá với nhà cung cấp AI giả (số không có trong trang bị loại, giá lệch chờ duyệt, trang sai tên miền bị bỏ), duyệt, nhập tay, nguồn và cài đặt.
- `test_flows`: gói Free/Premium, từ chối an toàn, đặt mua nhanh và hoa hồng, bếp ăn, tủ lạnh, AI chế độ mẫu, sàng lọc sức khỏe.
Bài kiểm thử không gọi mạng thật. DeepSeek và Tavily đã được thử thật bằng `ai_check` và `refresh_prices` (kết quả ở mục AI thật). Chưa thử trên máy phát triển: dựng ảnh Docker, gửi email SMTP thật, PostgreSQL thật (xem `TRIEN-KHAI.md`).

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `apps/planner` | `engine.py` (thuật toán), `inputs.py`, `services.py`, `viewmodel.py`, `market.py`, giao diện lập thực đơn |
| `apps/catalog` | Nguyên liệu, món, nhà bán, **báo giá có nguồn và ngày** (`PriceQuote`), **trang Quản lý giá** (`views.py`, `pricing.py`), lệnh `refresh_prices`, admin, `seed/catalog.json` |
| `apps/accounts` | Đăng nhập, gói, hạn mức, thanh toán mô phỏng |
| `apps/pantry` | Tủ lạnh, bộ hiểu câu gõ tự do (`parser.py`) |
| `apps/shopping` | So giá, tối ưu nhiều cửa hàng, giỏ hàng đối tác, hoa hồng, chi tiêu theo tháng |
| `apps/kitchens` | Bếp ăn 50–500 suất |
| `apps/ai` | `provider.py` (DeepSeek, Tavily, bộ ghép dự phòng, mock), `services.py` (các pipeline), `safety.py`, việc nền |
| `apps/community` | Tin cộng đồng và trò chuyện (mô phỏng) |
| `apps/web` | Trang giới thiệu, bảng giá, dữ liệu và phương pháp |
| `tools/` | Xuất dữ liệu và đáp án chuẩn từ bản JS gốc (`../src`), `copy_ai_keys.py` chép khóa AI từ dự án khác |
| `deploy/` | Khởi động Docker (`entrypoint.sh`), việc định kỳ (`refresh_loop.sh`), `Caddyfile`, lịch `cron.example` và `schedule-refresh.ps1` |

## Hướng phát triển (chưa có trong bản này)

Nối giỏ hàng/hoa hồng thật với siêu thị; cổng thanh toán thật (VietQR/SePay...); hàng đợi việc nền (Celery/Redis) thay luồng nền; kiểm thử PostgreSQL thật (đã hỗ trợ qua `DATABASE_URL`, chưa chạy thử); nhận diện ảnh tủ lạnh (cần mô hình có ảnh, DeepSeek hiện chưa hỗ trợ); chat thời gian thực giữa người dùng; triển khai (`DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `collectstatic`).
