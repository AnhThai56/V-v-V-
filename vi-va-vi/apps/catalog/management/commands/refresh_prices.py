"""Làm mới giá từ web bằng AI (chạy tay hoặc đặt lịch bằng cron / Windows Task Scheduler).

    python manage.py refresh_prices                    # giá còn là giá mẫu, tối đa 30 mục
    python manage.py refresh_prices --scope stale --limit 50 --suppliers a,b
    python manage.py refresh_prices --mode review      # mọi giá vào hàng chờ duyệt thay vì tự áp dụng

Cần DEEPSEEK_API_KEY trong .env. Không có khóa thì lệnh dừng, không ghi giá mẫu giả làm giá web.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.ai import provider, services
from apps.catalog import pricing
from apps.catalog.catalog import get_catalog
from apps.catalog.models import PriceSettings


class Command(BaseCommand):
    help = 'Làm mới giá nguyên liệu từ web bằng AI'

    def add_arguments(self, p):
        p.add_argument('--scope', choices=[k for k, _ in pricing.SCOPES], default='missing')
        p.add_argument('--limit', type=int, default=30, help='Số mục tối đa (mỗi mục = 1 lần tìm + 1 lần đọc trang + 1 lần hỏi mô hình)')
        p.add_argument('--suppliers', default='', help='Mã nhà bán, cách nhau bằng dấu phẩy (mặc định: tất cả nơi có website)')
        p.add_argument('--mode', choices=['auto', 'review'], default=None, help='auto: áp dụng giá có nguồn hợp lệ; review: chờ duyệt')
        p.add_argument('--user', default='', help='Tên người chạy (mặc định: nhân viên đầu tiên)')

    def handle(self, *args, **o):
        if not provider.is_live():
            self.stdout.write('Chưa có DEEPSEEK_API_KEY (hoặc AI_PROVIDER=mock): không có gì để làm. Điền khóa vào .env rồi chạy lại.')
            return
        User = get_user_model()
        user = User.objects.filter(username=o['user']).first() if o['user'] else User.objects.filter(is_staff=True).order_by('id').first()
        if not user:
            raise CommandError('Chưa có tài khoản nhân viên. Chạy: python manage.py createsuperuser')
        ps = PriceSettings.get()
        mode = o['mode'] or ('auto' if ps.auto_apply else 'review')
        sups = [s for s in o['suppliers'].split(',') if s]
        limit = max(1, min(o['limit'], ps.batch_limit // 2))
        pairs = pricing.refresh_pairs(o['scope'], sups, limit)
        if not pairs:
            self.stdout.write('Không có mục nào cần làm mới.')
            return
        cat = get_catalog()
        self.stdout.write(f'Làm mới {len(pairs)} mục ({o["scope"]}), chế độ {mode}...')
        job = services.start_job(user, 'price_refresh', {'pairs': pairs, 'budget_calls': ps.batch_limit, 'apply_mode': mode, 'admin': True},
                                 lambda j: services.run_price_refresh(j, cat), sync=True)
        if job.status == 'error':
            raise CommandError(job.error)
        quotes = job.result.get('quotes', [])
        self.stdout.write(self.style.SUCCESS(f'Xong: {len(quotes)} giá lấy được, {sum(1 for q in quotes if q["status"] == "ok")} hợp lệ, '
                                             f'{len(job.result.get("errors", []))} mục không lấy được; {job.search_calls} lần tìm, {job.fetch_calls} lần đọc trang.'))
        for e in job.result.get('errors', [])[:10]:
            self.stdout.write(f'  - {e}')
