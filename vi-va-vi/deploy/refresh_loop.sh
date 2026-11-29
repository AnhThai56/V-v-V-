#!/bin/sh
# Việc định kỳ trong Docker (dịch vụ "jobs"): mỗi PRICE_REFRESH_HOURS giờ (mặc định 24) làm mới giá từ web nếu có khóa AI,
# rồi sao lưu cơ sở dữ liệu. Giá lấy về vào hàng chờ duyệt, nhân viên duyệt ở Quản lý giá → Chờ duyệt.
HOURS="${PRICE_REFRESH_HOURS:-24}"
while true; do
    if [ -n "$DEEPSEEK_API_KEY" ]; then
        python manage.py refresh_prices --scope stale --limit "${PRICE_REFRESH_LIMIT:-30}" --mode review \
            || echo "refresh_prices lỗi, thử lại ở lượt sau."
    else
        echo "Chưa có DEEPSEEK_API_KEY, bỏ qua làm mới giá."
    fi
    python manage.py backup_db --keep "${BACKUP_KEEP:-14}" || echo "backup_db lỗi (với PostgreSQL hãy dùng pg_dump)."
    sleep $((HOURS * 3600))
done
