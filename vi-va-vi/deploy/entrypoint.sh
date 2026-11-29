#!/bin/sh
# Khởi động web: áp migration, nạp danh mục lần đầu, dọn việc AI bị bỏ dở, tạo tài khoản quản trị nếu có biến môi trường,
# rồi chạy lệnh được truyền vào (mặc định: gunicorn). Dùng cho Docker và Procfile.
set -e

python manage.py migrate --noinput
python manage.py seed_catalog --if-empty          # chỉ nạp khi danh mục trống, không đè chỉnh sửa ở trang quản trị
python manage.py ai_cleanup

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
    python manage.py createsuperuser --noinput --email "${DJANGO_SUPERUSER_EMAIL:-admin@example.com}" \
        || echo "Không tạo mới tài khoản quản trị $DJANGO_SUPERUSER_USERNAME (có thể đã tồn tại), giữ nguyên."
fi

exec "$@"
