# Hướng dẫn chạy Vị và Ví

Bản này chạy được ngay trên máy cá nhân để xem thử, không cần cài gì ngoài Python. **Gói không chứa khóa API**, nên AI sẽ ở chế độ mẫu cho tới khi bạn tự điền khóa (xem mục 3).

## 1. Chạy trên Windows (bấm đúp)

**Cần:** Windows 10 hoặc 11, [Python 3.11 trở lên](https://www.python.org/downloads/) (khi cài nhớ tick **Add python.exe to PATH**), và kết nối internet ở lần chạy đầu để tải thư viện.

1. Giải nén file zip vào một thư mục có **đường dẫn ngắn**, ví dụ `C:\vivavi`. Đừng giải nén sâu trong nhiều thư mục lồng nhau, Windows giới hạn độ dài đường dẫn và việc cài thư viện sẽ lỗi.
2. Bấm đúp **`CHAY-VIVAVI.bat`**.
3. Lần đầu mất khoảng 2 đến 5 phút: tạo môi trường `.venv`, cài thư viện, kiểm tra cơ sở dữ liệu. Xong tự mở trình duyệt ở **http://localhost:8000**. Những lần sau chỉ mất vài giây.
4. Muốn tắt web: đóng cửa sổ đen đang chạy.

### Đăng nhập: không có mật khẩu

Ở trang đăng nhập, kéo xuống ô **"Dùng thử nhanh"** rồi bấm một nút:

| Nút | Tài khoản | Dùng để xem |
|---|---|---|
| Dùng thử gói Miễn phí | `demo_free` | Gói Miễn phí: 1 thành viên, tối đa 3 ngày, 5 thực đơn mỗi tháng |
| Dùng thử gói Premium | `demo_premium` | Đủ tính năng: nhiều thành viên, tủ lạnh nâng cao, tối ưu nhiều cửa hàng |
| Dùng thử Bếp ăn doanh nghiệp | `demo_bep` | Bếp ăn 50 đến 500 suất, đơn nhập hàng gộp |
| Dùng thử Quản trị giá (nhân viên) | `demo_admin` | Quản lý giá, duyệt giá lấy từ web, gói và hạn mức, trang `/quan-tri/` |

Gõ tên `demo_...` vào ô tên đăng nhập sẽ **không** vào được vì các tài khoản này không có mật khẩu. Muốn tài khoản riêng: vào `/dang-ky/`, tự đặt mật khẩu (tối thiểu 8 ký tự, không toàn số).

## 2. Chạy bằng dòng lệnh (mọi hệ điều hành)

Mở PowerShell (hoặc terminal) trong thư mục đã giải nén:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py runserver 8000
```

Trên macOS và Linux thay `.venv\Scripts\python` bằng `.venv/bin/python`. Rồi mở http://localhost:8000.

Nếu cổng 8000 đang bận, đổi sang cổng khác (ví dụ `runserver 8010`) và mở http://localhost:8010.

## 3. Bật AI thật (khóa API không có trong gói)

Không có khóa thì **mọi tính năng vẫn chạy**: thực đơn, dinh dưỡng, dị ứng, ngân sách, đi chợ, tủ lạnh đều do thuật toán làm. Chỉ các kết quả AI (so giá, tìm công thức, trợ lý tìm web) hiện nhãn **"Dữ liệu mẫu"** và là số mô phỏng, không phải giá thật.

Muốn AI thật bạn cần:
- **DeepSeek** (bắt buộc): tạo khóa ở platform.deepseek.com, nạp một ít số dư.
- **Tavily** (tùy chọn, tìm trang tốt hơn): tạo khóa ở tavily.com, gói miễn phí có 1.000 credit mỗi tháng.

Điền khóa:

1. Tạo tệp `.env` từ mẫu: `Copy-Item .env.example .env` (hoặc chép tay).
2. Mở `.env` bằng Notepad, điền ngay sau dấu `=` (không dấu cách, không ngoặc kép):
   ```
   DEEPSEEK_API_KEY=sk-...
   TAVILY_API_KEY=tvly-...
   ```
3. Đóng cửa sổ đen rồi bấm đúp `CHAY-VIVAVI.bat` lại. Các màn hình AI sẽ hiện nhãn **"AI thật"**.
4. Kiểm tra khóa: `.venv\Scripts\python manage.py ai_check` (tốn khoảng 0,01 USD).

Đã có khóa trong `.env` của một dự án khác trên máy: `.venv\Scripts\python tools\copy_ai_keys.py "đường\dẫn\.env"` chép sang mà không in khóa ra. Chi phí tính vào tài khoản của dự án nguồn.

**Giữ khóa kín:** không dán khóa vào chat hay email, không đưa `.env` vào git hay file zip (`.env` đã nằm trong `.gitignore`).

**Chi phí:** mục **"AI tự so giá"** ở thanh bên trái trang Lập thực đơn mặc định bật, nên mỗi lần lập thực đơn AI tự tìm giá (khoảng 0,05 đến 0,3 USD một lần, kèm 1 lượt AI trong ngày). Bỏ tick mục đó nếu không muốn tốn tiền. Gói Miễn phí có 3 lượt AI mỗi ngày, Premium 60.

## 4. Cơ sở dữ liệu đi kèm

Tệp `db.sqlite3` ở thư mục gốc là cơ sở dữ liệu thử đã có sẵn dữ liệu, nên mở lên là xem được ngay:

- 62 nguyên liệu, 61 món, 4 nhà bán, giá mô phỏng.
- 4 tài khoản demo ở trên (không mật khẩu). Tài khoản Miễn phí và Premium đã có vài thực đơn mẫu cùng tủ lạnh mẫu, tài khoản Bếp ăn có một bếp mẫu.
- **11 giá lấy từ web thật** (Bách Hóa Xanh, Co.opmart, WinMart) đang chờ duyệt: đăng nhập bằng nút *Dùng thử Quản trị giá*, vào **Quản lý giá → Chờ duyệt** để xem. Trong đó có vài giá hơi khác loại hàng, để bạn thấy bước duyệt.
- Mình đã xóa các phiên đăng nhập cũ và tài khoản kiểm thử, và đặt lại bộ đếm lượt dùng của tài khoản demo.

Đây là **dữ liệu thử, không dùng làm dữ liệu thật**.

- **Muốn bắt đầu lại từ đầu:** đóng web, xóa `db.sqlite3`, bấm đúp `CHAY-VIVAVI.bat`. Nó tạo cơ sở dữ liệu mới, nạp danh mục và tài khoản demo (mất các thực đơn mẫu và 11 giá chờ duyệt).
- **Sao lưu:** chép tệp `db.sqlite3` ra nơi khác, hoặc `.venv\Scripts\python manage.py backup_db` (ghi vào thư mục `backups`, an toàn cả khi web đang chạy).
- **Tài khoản quản trị có mật khẩu riêng:** `.venv\Scripts\python manage.py createsuperuser`, nhập mật khẩu khi được hỏi (mật khẩu không hiện khi gõ).

## 5. Xem thử theo thứ tự (khoảng 5 phút)

1. Bấm *Dùng thử gói Premium*, vào **Lập thực đơn**, bấm nút **Lập thực đơn**. Thực đơn hiện trong vài giây.
2. Xem các tab **Dinh dưỡng**, **Tài chính**, **Đi chợ**. Ở tab Đi chợ có phần **AI so sánh sản phẩm, chọn rẻ nhất** (có khóa thì chạy khoảng nửa phút đến 1 phút, không có thì hiện dữ liệu mẫu).
3. Bấm **Phương án khác** để lập lại thực đơn, hoặc biểu tượng đổi món ở từng món.
4. Bấm **Vì sao chọn thực đơn này?** để xem phần giải thích.
5. Đăng xuất, bấm *Dùng thử Quản trị giá*, vào **Quản lý giá** để xem bảng phủ giá và hàng chờ duyệt.
6. Thử thêm **Tủ lạnh**, **Thị trường**, **Cộng đồng**, **Bếp ăn**, **Trợ lý AI**.

## 6. Chạy kiểm thử

```powershell
.venv\Scripts\python manage.py test apps
```

Có 171 bài, chạy khoảng 1 đến 2 phút, không gọi mạng thật nên không tốn tiền AI.

## 7. Lỗi thường gặp

| Triệu chứng | Cách xử lý |
|---|---|
| "Khong tim thay Python" | Cài Python 3.11 trở lên, nhớ tick *Add python.exe to PATH*, rồi chạy lại |
| "Khong tao duoc moi truong ao" hoặc lỗi dài dòng khi cài thư viện | Đường dẫn thư mục quá dài: giải nén vào `C:\vivavi` |
| "Cai thu vien that bai" | Kiểm tra mạng, hoặc proxy, rồi bấm đúp lại. Đã tải được một phần thì lần sau tải tiếp |
| Cổng 8000 đang bận | Tắt cửa sổ web cũ, hoặc chạy `runserver 8010` |
| Không thấy ô "Dùng thử nhanh" | `.env` đang có `DJANGO_DEBUG=0` làm tắt chế độ thử. Đặt `DJANGO_DEBUG=1` hoặc xóa dòng đó |
| AI vẫn hiện "Dữ liệu mẫu" | Chưa điền khóa vào `.env`, hoặc chưa khởi động lại web sau khi điền |
| "Đã dùng hết lượt" | Hết hạn mức gói. Dùng tài khoản *Premium*, hoặc đợi sang ngày mới (AI) hay tháng mới (lập thực đơn) |
| Bách Hóa Xanh không có giá | Bình thường: trang này tải giá bằng JavaScript nên công cụ đọc trang hay không thấy. Xem phần "mục không lấy được" |
| Muốn hỏi lỗi khác | Chụp màn hình cửa sổ đen (nơi chạy web), đó là nhật ký lỗi |

## 8. Đưa lên máy chủ thật

Bản này chỉ để xem thử trên máy cá nhân. Chạy công khai (HTTPS, email quên mật khẩu, sao lưu, Docker) xem **`TRIEN-KHAI.md`**. Khi đó **không** dùng `db.sqlite3` đi kèm và tắt chế độ *Dùng thử* (đặt `DJANGO_DEBUG=0`), vì nút đó cho vào cả tài khoản nhân viên mà không cần mật khẩu.

## Các tệp chính

| Tệp hoặc thư mục | Nội dung |
|---|---|
| `CHAY-VIVAVI.bat` | Chạy bằng một cú bấm đúp trên Windows |
| `db.sqlite3` | Cơ sở dữ liệu thử kèm sẵn |
| `.env.example` | Mẫu cấu hình, chép thành `.env` để điền khóa AI |
| `README.md` | Mô tả dự án, thuật toán, kiểm thử |
| `TRIEN-KHAI.md` | Hướng dẫn đưa lên máy chủ |
| `KE-HOACH.md` | Các giai đoạn đã làm và việc còn thiếu |
| `apps/` | Mã nguồn các ứng dụng Django |
