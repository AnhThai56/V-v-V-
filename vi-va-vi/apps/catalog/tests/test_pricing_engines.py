"""Đường ống lấy giá chạy thật qua Hybrid (Tavily + DeepSeek) với httpx giả lập theo từng điểm cuối: kiểm tra thứ tự công cụ,
dự phòng khi Tavily hết hạn mức hoặc không có trang, và cài đặt chọn công cụ ở trang quản lý giá."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.ai.models import AIJob
from apps.catalog.catalog import reset_cache
from apps.catalog.models import PriceQuote, PriceSettings

User = get_user_model()


class Resp:
    def __init__(self, code=200, data=None, headers=None):
        self.status_code, self._data, self.headers = code, data if data is not None else {}, headers or {}

    def json(self):
        return self._data


class Net:
    """Giả lập mạng: Tavily Search/Extract, DeepSeek Search/Fetch, DeepSeek chat. Ghi lại mọi lần gọi."""

    def __init__(self, tavily_search=None, tavily_status=200, ds_search=True):
        self.calls, self.tavily_search, self.tavily_status, self.ds_search = [], tavily_search, tavily_status, ds_search

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append((url, json))
        if url.startswith('https://api.tavily.com'):
            if self.tavily_status != 200:
                return Resp(self.tavily_status, {'detail': {'error': 'limit'}})
            if url.endswith('/search'):
                dom = json['include_domains'][0]
                rows = self.tavily_search if self.tavily_search is not None else [{'title': 'Sản phẩm', 'url': f'https://www.{dom}/tavily', 'content': 'x', 'score': 0.9}]
                return Resp(200, {'results': rows})
            return Resp(200, {'results': [{'url': json['urls'][0], 'raw_content': 'Giá bán 150.000đ/kg'}], 'failed_results': []})
        if url.endswith('/v1/tools/search'):
            dom = json['query'].split('site:')[1].split(' ')[0]
            return Resp(200, {'results': [{'title': 'Sản phẩm', 'url': f'https://www.{dom}/deepseek', 'snippet': 'x', 'summary': 'x', 'content': '', 'rerank_score': 1}] if self.ds_search else []})
        if url.endswith('/v1/tools/fetch'):
            return Resp(200, {'title': 'Sản phẩm', 'content': 'Giá bán 150.000đ/kg'})
        if url.endswith('/chat/completions'):
            return Resp(200, {'choices': [{'message': {'content': '{"found": true, "price_vnd": 150000, "per_quantity": 1, "per_unit": "kg"}'}}],
                              'usage': {'prompt_tokens': 800, 'completion_tokens': 30}})
        raise AssertionError(f'gọi lạ: {url}')

    def n(self, suffix):
        return len([c for c in self.calls if c[0].endswith(suffix)])

    def ds_n(self, suffix):
        return len([c for c in self.calls if c[0].startswith('https://api.deepseek.com') and c[0].endswith(suffix)])


KEYS = dict(AI_SYNC_JOBS=True, DEMO_MODE=True, AI_PROVIDER='deepseek', DEEPSEEK_API_KEY='sk-test', DEEPSEEK_BASE_URL='https://api.deepseek.com',
            DEEPSEEK_MODEL='deepseek-flash', TAVILY_API_KEY='tvly-test', TAVILY_BASE_URL='https://api.tavily.com', TAVILY_EXTRACT_DEPTH='basic')


@override_settings(**KEYS)
class EnginePipeline(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.staff = User.objects.create_user('nv9', 'nv9@example.com', 'pw-Test-12345', is_staff=True)

    def setUp(self):
        reset_cache()
        PriceSettings.objects.update_or_create(pk=1, defaults={'batch_limit': 200, 'search_engine': 'auto'})
        mock.patch('apps.ai.provider.time.sleep').start()
        self.addCleanup(mock.patch.stopall)
        self.client.force_login(self.staff)

    def run_refresh(self, net, limit=3, sup='a', mode='auto'):
        with mock.patch('apps.ai.provider.httpx.post', side_effect=net.post):
            r = self.client.post('/quan-ly-gia/lam-moi/', {'scope': 'missing', 'limit': str(limit), 'mode': mode, 'sup': [sup]})
        self.assertEqual(r.status_code, 200)
        return AIJob.objects.filter(kind='price_refresh').first()

    def test_tavily_first_with_include_domains(self):
        net = Net()
        job = self.run_refresh(net)
        self.assertEqual(job.status, 'done')
        self.assertEqual(net.n('/search'), 3)
        self.assertEqual(net.ds_n('/v1/tools/search'), 0)                       # Tavily trả lời được nên DeepSeek Search không bị gọi
        for url, body in net.calls:
            if url.endswith('/search'):
                self.assertEqual(body['include_domains'], ['bachhoaxanh.com'])
                self.assertTrue(body['query'].endswith(' giá'))
        self.assertTrue(job.result['quotes'])
        self.assertTrue(all(q['via'] == 'tavily' for q in job.result['quotes']))
        self.assertIn('Tavily', job.engines)
        self.assertGreater(job.cost, 0)
        self.assertTrue(PriceQuote.objects.filter(kind='ai', source_url__contains='/tavily').exists())      # giá ghi kèm đường dẫn Tavily tìm ra
        self.assertContains(self.client.get(f'/quan-ly-gia/viec/{job.pk}/'), 'tavily')

    def test_falls_back_to_deepseek_when_tavily_limit_is_exhausted(self):
        net = Net(tavily_status=432)
        job = self.run_refresh(net)
        self.assertEqual(job.status, 'done')
        self.assertEqual(net.n('/search') - net.ds_n('/v1/tools/search'), 1)    # Tavily chỉ bị gọi một lần rồi bị loại
        self.assertEqual(net.ds_n('/v1/tools/search'), 3)
        self.assertTrue(job.result['quotes'])
        self.assertTrue(all(q['via'] == 'deepseek' for q in job.result['quotes']))
        self.assertEqual(job.result['errors'], [])

    def test_falls_back_when_tavily_has_nothing_on_the_domain(self):
        net = Net(tavily_search=[{'title': 'Khác', 'url': 'https://khac.example.com/x', 'content': 'x', 'score': 0.5}])
        job = self.run_refresh(net)
        self.assertTrue(job.result['quotes'])
        self.assertTrue(all(q['via'].startswith('deepseek') for q in job.result['quotes']))
        self.assertEqual(net.n('/search') - net.ds_n('/v1/tools/search'), 3)    # Tavily vẫn được thử trước ở mỗi mục

    def test_deepseek_only_setting_never_calls_tavily(self):
        PriceSettings.objects.filter(pk=1).update(search_engine='deepseek')
        net = Net()
        job = self.run_refresh(net)
        self.assertTrue(job.result['quotes'])
        self.assertEqual(net.n('/search'), net.ds_n('/v1/tools/search'))
        self.assertFalse([c for c in net.calls if c[0].startswith('https://api.tavily.com')])

    def test_fatal_from_all_engines_stops_the_run(self):
        net = Net(tavily_status=401)
        with mock.patch.object(net, 'post', wraps=net.post):
            def post(url, headers=None, json=None, timeout=None):
                if url.startswith('https://api.deepseek.com/v1/tools'):
                    return Resp(402, {'error': {'message': 'Insufficient Balance'}})
                return Net.post(net, url, headers, json, timeout)
            net.post = post
            job = self.run_refresh(net, limit=5)
        self.assertEqual(job.status, 'done')
        self.assertEqual(job.result['quotes'], [])
        self.assertTrue(any('hết số dư' in e for e in job.result['errors']))      # báo đúng lý do của công cụ cuối cùng
        self.assertEqual(len(job.result['errors']), 1)                          # dừng ngay, không gọi lặp cho 5 mục

    def test_settings_page_saves_engine_and_shows_status(self):
        r = self.client.get('/quan-ly-gia/nguon/')
        self.assertContains(r, 'Tavily')
        self.assertContains(r, 'Tavily → DeepSeek')
        self.client.post('/quan-ly-gia/nguon/', {'act': 'settings', 'min_ratio': '0.35', 'max_ratio': '3', 'stale_days': '7', 'batch_limit': '60', 'search_engine': 'deepseek'})
        self.assertEqual(PriceSettings.get().search_engine, 'deepseek')
        self.assertContains(self.client.get('/quan-ly-gia/nguon/'), 'thứ tự đang dùng')
        self.client.post('/quan-ly-gia/nguon/', {'act': 'settings', 'min_ratio': '0.35', 'max_ratio': '3', 'stale_days': '7', 'batch_limit': '60', 'search_engine': 'bậy'})
        self.assertEqual(PriceSettings.get().search_engine, 'deepseek')          # giá trị lạ bị bỏ qua
        with override_settings(TAVILY_API_KEY=''):
            PriceSettings.objects.filter(pk=1).update(search_engine='auto')
            self.assertContains(self.client.get('/quan-ly-gia/nguon/'), 'Chưa có khóa')

    def test_number_inputs_never_get_comma_decimals(self):
        """Ô nhập kiểu số chỉ nhận dấu chấm thập phân: định dạng kiểu Việt ("0,35") làm ô trống."""
        import re
        from datetime import date

        from apps.catalog.models import Ingredient
        from apps.pantry.models import PantryItem
        PantryItem.objects.create(user=self.staff, ingredient=Ingredient.objects.get(code='trung_ga'), qty=1.5, added=date.today(), loc='mat')
        for url in ('/quan-ly-gia/nguon/', '/quan-ly-gia/goi/', '/tu-lanh/', '/lap-thuc-don/', '/bep-an/'):
            html = self.client.get(url).content.decode()
            for tag in re.findall(r'<input[^>]*type="number"[^>]*>', html):
                m = re.search(r'value="([^"]*)"', tag)
                if m and m.group(1):
                    self.assertRegex(m.group(1), r'^\d+(\.\d+)?$', f'{url}: {tag}')
        html = self.client.get('/quan-ly-gia/nguon/').content.decode()
        for name in ('commission', 'min_ratio', 'max_ratio'):
            self.assertRegex(html, rf'name="{name}"[^>]*value="\d+(\.\d+)?"|value="\d+(\.\d+)?"[^>]*name="{name}"')
        self.assertIn('value="1.5"', self.client.get('/tu-lanh/').content.decode())
