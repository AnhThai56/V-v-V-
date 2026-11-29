"""Thử các khóa AI trong .env và in kết quả thật của từng điểm gọi (không in khóa).

    python manage.py ai_check

Kiểm tra: DeepSeek chat, DeepSeek Search, DeepSeek Fetch; nếu có TAVILY_API_KEY thì cả Tavily Search và Tavily Extract.
Mỗi lần thử tốn rất ít (vài lần gọi); xem số credit/token đã dùng ở cuối.
"""
from django.conf import settings
from django.core.management.base import BaseCommand

from apps.ai import provider


class Command(BaseCommand):
    help = 'Kiểm tra khóa DeepSeek và Tavily cùng các điểm gọi chat, search, fetch, extract'

    def handle(self, *args, **opts):
        out = self.stdout
        if not provider.is_live():
            out.write('Chưa có DEEPSEEK_API_KEY (hoặc AI_PROVIDER=mock): hệ thống đang chạy chế độ dữ liệu mẫu.')
            out.write('Điền khóa vào file .env rồi chạy lại lệnh này. Không dán khóa vào chat hay vào mã nguồn.')
            return
        usage = provider.Usage()
        ds = provider.DeepSeek(usage)
        out.write(f'DeepSeek: model {settings.DEEPSEEK_MODEL} · {settings.DEEPSEEK_BASE_URL}')
        checks = [('DeepSeek chat', lambda: ds.chat([{'role': 'user', 'content': 'Trả lời đúng một từ: ok'}], max_tokens=5)),
                  ('DeepSeek search', lambda: [p.url for p in ds.search('giá thịt ba rọi', limit=3, domains=['bachhoaxanh.com'])]),
                  ('DeepSeek fetch', lambda: len(ds.fetch('https://www.bachhoaxanh.com').text))]
        if settings.TAVILY_API_KEY:
            tv = provider.Tavily(usage)
            out.write(f'Tavily: {settings.TAVILY_BASE_URL} · extract_depth {settings.TAVILY_EXTRACT_DEPTH}')
            checks += [('Tavily search', lambda: [p.url for p in tv.search('giá thịt ba rọi', limit=3, domains=['bachhoaxanh.com'])]),
                       ('Tavily extract', lambda: len(tv.fetch('https://www.bachhoaxanh.com').text))]
        else:
            out.write('Tavily: chưa có TAVILY_API_KEY (tùy chọn); chỉ dùng DeepSeek Search và Fetch.')
        for name, fn in checks:
            try:
                self.stdout.write(self.style.SUCCESS(f'{name}: OK -> {fn()}'))
            except provider.AIError as e:
                self.stdout.write(self.style.ERROR(f'{name}: lỗi -> {e}'))
        out.write(f'Thứ tự công cụ tìm kiếm đang dùng: {" → ".join(provider.engine_order())}')
        out.write(f'Đã dùng: token vào {usage.tokens_in}, ra {usage.tokens_out}; DeepSeek search {usage.ds_search}, fetch {usage.ds_fetch}; '
                  f'Tavily {usage.tv_search:g} credit search + {usage.tv_extract:g} credit extract; ước tính ≤ {usage.cost():.4f} USD.')
