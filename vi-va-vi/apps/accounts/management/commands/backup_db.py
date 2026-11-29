"""Sao lưu cơ sở dữ liệu SQLite bằng API sao lưu trực tuyến của SQLite: an toàn khi web đang chạy, không cần dừng máy chủ.

    python manage.py backup_db                      # ghi vào thư mục backups/ cạnh tệp cơ sở dữ liệu, giữ 14 bản mới nhất
    python manage.py backup_db --dir /mnt/backup --keep 30

Khôi phục: dừng web, chép bản sao lưu đè lên tệp cơ sở dữ liệu (xóa tệp -wal và -shm cũ nếu có), chạy lại web.
Với PostgreSQL dùng pg_dump (lệnh này dừng và nhắc lại).
"""
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

PREFIX = 'vivavi-'


def backup_sqlite(src, dest_dir, keep=14, now=None):
    """Sao lưu tệp SQLite `src` vào `dest_dir`, giữ `keep` bản mới nhất. Trả về đường dẫn bản mới."""
    src, dest_dir = Path(src), Path(dest_dir)
    if not src.is_file():
        raise FileNotFoundError(f'Không thấy tệp cơ sở dữ liệu {src}.')
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f'{PREFIX}{(now or datetime.now()):%Y%m%d-%H%M%S}.sqlite3'
    source = sqlite3.connect(str(src))
    target = sqlite3.connect(str(dest))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    for old in sorted(dest_dir.glob(f'{PREFIX}*.sqlite3'))[:-max(1, keep)]:
        old.unlink()
    return dest


class Command(BaseCommand):
    help = 'Sao lưu cơ sở dữ liệu SQLite'

    def add_arguments(self, parser):
        parser.add_argument('--dir', default='', help='Thư mục chứa bản sao lưu (mặc định: backups/ cạnh tệp cơ sở dữ liệu)')
        parser.add_argument('--keep', type=int, default=14, help='Số bản giữ lại (mặc định 14)')

    def handle(self, *args, **opts):
        db = settings.DATABASES['default']
        if 'sqlite3' not in db['ENGINE']:
            raise CommandError('Đang dùng PostgreSQL: sao lưu bằng pg_dump, ví dụ  pg_dump "$DATABASE_URL" -Fc -f vivavi.dump')
        src = Path(db['NAME'])
        dest = backup_sqlite(src, opts['dir'] or src.parent / 'backups', opts['keep'])
        self.stdout.write(f'Đã sao lưu {src.name} → {dest} ({dest.stat().st_size / 1e6:.2f} MB).')
