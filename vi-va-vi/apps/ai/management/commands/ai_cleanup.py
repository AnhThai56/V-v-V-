"""Đánh dấu lỗi các việc AI nền bị bỏ dở (máy chủ khởi động lại khi việc còn chạy).

    python manage.py ai_cleanup              # việc đang chờ hoặc đang chạy quá 5 phút
    python manage.py ai_cleanup --minutes 0  # mọi việc đang chờ hoặc đang chạy

Chạy tự động mỗi lần khởi động bằng deploy/entrypoint.sh; ngoài ra mỗi lần bắt đầu một việc mới, hệ thống dọn các việc quá 20 phút.
"""
from django.core.management.base import BaseCommand

from apps.ai import services


class Command(BaseCommand):
    help = 'Đánh dấu lỗi các việc AI nền bị bỏ dở'

    def add_arguments(self, parser):
        parser.add_argument('--minutes', type=int, default=5, help='Chỉ xử lý việc đã tạo quá số phút này (mặc định 5)')

    def handle(self, *args, **opts):
        n = services.fail_stale_jobs(max(0, opts['minutes']))
        self.stdout.write(f'Đã đánh dấu lỗi {n} việc AI bị bỏ dở.' if n else 'Không có việc AI nào bị bỏ dở.')
