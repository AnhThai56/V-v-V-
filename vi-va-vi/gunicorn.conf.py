"""Cấu hình gunicorn cho Linux và Docker (Windows dùng waitress, xem TRIEN-KHAI.md).

Mọi giá trị đọc từ biến môi trường để đổi mà không sửa tệp này.
"""
import multiprocessing
import os

# PaaS (Render, Railway, Heroku...) đặt cổng qua PORT; Docker dùng 8000.
bind = os.environ.get('GUNICORN_BIND') or f'0.0.0.0:{os.environ.get("PORT", "8000")}'
workers = int(os.environ.get('WEB_CONCURRENCY', min(4, multiprocessing.cpu_count() * 2 + 1)))
worker_class = 'gthread'
threads = int(os.environ.get('GUNICORN_THREADS', '4'))
# Việc AI tìm giá chạy ở luồng nền nên không giữ yêu cầu web lâu; chat và giải thích gọi DeepSeek trực tiếp nên chừa thời gian.
timeout = int(os.environ.get('GUNICORN_TIMEOUT', '90'))
graceful_timeout = 30
keepalive = 5
accesslog = '-'
errorlog = '-'
# Đứng sau Caddy/nginx trong mạng riêng: tin tiêu đề X-Forwarded-*. Nếu mở thẳng cổng gunicorn ra internet, đặt FORWARDED_ALLOW_IPS=127.0.0.1.
forwarded_allow_ips = os.environ.get('FORWARDED_ALLOW_IPS', '*')
