"""Kiểm thử trang Quản lý giá: quyền, bảng phủ giá, chọn mục làm mới, đường ống lấy giá (có nhà cung cấp AI giả, không gọi mạng),
duyệt giá, nhập tay, nguồn và cài đặt."""
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.ai import provider
from apps.catalog import pricing
from apps.catalog.catalog import Catalog, get_catalog, reset_cache
from apps.catalog.models import Ingredient, PriceQuote, PriceSettings, Supplier

User = get_user_model()


class FakeAI:
    """Giả lập DeepSeek: trang web có sẵn nội dung, mô hình trích giá theo bảng đáp án."""
    live = True

    def __init__(self, pages, answers):
        self.pages, self.answers, self.usage = pages, answers, provider.Usage()

    def search(self, query, limit=5, domains=None, **kw):
        self.usage.search_calls += 1
        name = query[:-len(' giá')] if query.endswith(' giá') else query
        domain = domains[0]
        out = [provider.Page(url=u, title=t) for (n, d), (u, t, _text) in self.pages.items() if n == name and d == domain]
        # một kết quả sai tên miền để kiểm tra bộ lọc
        out.append(provider.Page(url='https://khac.example.com/x', title='sai tên miền'))
        return out

    def fetch(self, url, max_chars=None, **kw):
        self.usage.fetch_calls += 1
        for (_n, _d), (u, t, text) in self.pages.items():
            if u == url:
                return provider.Page(url=u, title=t, text=text)
        raise provider.AIError('không có trang')

    def chat_json(self, messages, **kw):
        user = messages[-1]['content']
        name = user.split('Sản phẩm cần tìm: ')[1].split('\n')[0]
        return self.answers.get(name, {'found': False})


def fake_for(ings_sites):
    pages, answers = {}, {}
    for name, domain, url, text, answer in ings_sites:
        pages[(name, domain)] = (url, f'{name} · {domain}', text)
        answers[name] = answer
    return FakeAI(pages, answers)


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class PricingAdmin(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.staff = User.objects.create_user('nv', 'nv@example.com', 'pw-Test-12345', is_staff=True)
        cls.user = User.objects.create_user('kh', 'kh@example.com', 'pw-Test-12345')

    def setUp(self):
        reset_cache()
        PriceSettings.objects.update_or_create(pk=1, defaults={'batch_limit': 200})      # cho phép xử lý 100 mục mỗi lượt

    def test_web_price_beats_fresher_sample_price(self):
        ing, sup = Ingredient.objects.get(code='gao'), Supplier.objects.get(code='a')
        PriceQuote.objects.create(ingredient=ing, supplier=sup, price=24000, observed_on=date.today() - timedelta(days=20), kind='ai', status='ok', source_url='https://bachhoaxanh.com/gao')
        self.assertEqual(get_catalog(refresh=True).ing['gao']['prices']['a'], 24000)      # giá web 20 ngày tuổi vẫn thắng giá mẫu mới hơn
        self.assertEqual(get_catalog().ing['gao']['upd']['a'], 20)
        self.assertTrue(pricing.snapshot()['stats']['stale'] >= 1)

    # ------------------------------------------------------------- quyền
    def test_only_staff(self):
        urls = ['/quan-ly-gia/', '/quan-ly-gia/cho-duyet/', '/quan-ly-gia/nguon/', '/quan-ly-gia/nguyen-lieu/gao/']
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 302, u)              # chưa đăng nhập
        self.client.force_login(self.user)
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 302, u)              # không phải nhân viên
        self.assertEqual(self.client.post('/quan-ly-gia/lam-moi/', {'scope': 'all'}).status_code, 302)
        self.client.force_login(self.staff)
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 200, u)

    # ------------------------------------------------------------- bảng phủ giá
    def test_snapshot_counts_only_fetchable_suppliers(self):
        s = pricing.snapshot()['stats']
        self.assertEqual(s['pairs'], 62 * 3)             # chợ truyền thống không có website nên không tính
        self.assertEqual((s['web'], s['sample']), (0, 62 * 3))

    def test_refresh_pairs_scope_priority_and_limit(self):
        pairs = pricing.refresh_pairs('missing', limit=10 ** 6)
        self.assertEqual(len(pairs), 62 * 3)
        self.assertTrue(all(sid != 'd' for _c, sid in pairs))
        self.assertEqual(len(pricing.refresh_pairs('missing', ['a'], 5)), 5)
        self.assertEqual({sid for _c, sid in pricing.refresh_pairs('missing', ['b'], 100)}, {'b'})
        # đã có giá web mới: không còn ở phạm vi "chưa có giá web", nhưng vẫn ở phạm vi "tất cả"
        ing, sup = Ingredient.objects.get(code='gao'), Supplier.objects.get(code='a')
        PriceQuote.objects.create(ingredient=ing, supplier=sup, price=21000, observed_on=date.today(), kind='ai', status='ok', source_url='https://bachhoaxanh.com/x')
        self.assertNotIn(['gao', 'a'], pricing.refresh_pairs('stale', limit=10 ** 6))
        self.assertIn(['gao', 'a'], pricing.refresh_pairs('all', limit=10 ** 6))
        # giá web đã quá hạn: quay lại hàng cần làm mới
        PriceQuote.objects.filter(ingredient=ing, supplier=sup, kind='ai').update(observed_on=date.today() - timedelta(days=30))
        self.assertIn(['gao', 'a'], pricing.refresh_pairs('stale', limit=10 ** 6))
        self.assertEqual(pricing.snapshot()['stats']['stale'] >= 1, True)

    # ------------------------------------------------------------- đường ống lấy giá (nhà cung cấp AI giả)
    def test_live_pipeline_validates_prices(self):
        ba_roi = Catalog.from_seed().ing['thit_ba_roi']['name']
        trung = Catalog.from_seed().ing['trung_ga']['name']
        gao = Catalog.from_seed().ing['gao']['name']
        fake = fake_for([
            (ba_roi, 'bachhoaxanh.com', 'https://www.bachhoaxanh.com/thit-ba-roi', 'Thịt ba rọi heo 150.000đ/kg', {'found': True, 'price_vnd': 150000, 'per_quantity': 1, 'per_unit': 'kg'}),
            (trung, 'bachhoaxanh.com', 'https://www.bachhoaxanh.com/trung', 'Trứng gà vỉ 10 quả 35.000đ', {'found': True, 'price_vnd': 35000, 'per_quantity': 10, 'per_unit': 'quả'}),
            (gao, 'bachhoaxanh.com', 'https://www.bachhoaxanh.com/gao', 'Gạo tẻ 21.000đ/kg', {'found': True, 'price_vnd': 99999, 'per_quantity': 1, 'per_unit': 'kg'}),   # mô hình bịa số
        ])
        self.client.force_login(self.staff)
        with mock.patch('apps.ai.provider.is_live', return_value=True), mock.patch('apps.ai.provider.get_provider', return_value=fake):
            r = self.client.post('/quan-ly-gia/lam-moi/', {'scope': 'missing', 'limit': '100', 'mode': 'auto', 'sup': ['a']})
        self.assertEqual(r.status_code, 200)
        from apps.ai.models import AIJob
        job = AIJob.objects.filter(kind='price_refresh').first()
        self.assertEqual(job.status, 'done')
        got = {q['ing']: q for q in job.result['quotes']}
        self.assertEqual(set(got), {'thit_ba_roi', 'trung_ga'})                      # gạo bị loại vì số không có trong trang
        self.assertEqual(got['thit_ba_roi']['price'], 150000)
        self.assertEqual(got['trung_ga']['price'], 3500)                              # 35.000đ cho 10 quả → 3.500đ/quả
        self.assertTrue(all(q['url'].startswith('https://www.bachhoaxanh.com') for q in job.result['quotes']))   # không nhận trang sai tên miền
        self.assertTrue(any('không khớp' in e for e in job.result['errors']))
        # chế độ tự áp dụng: giá hợp lệ vào bảng giá, có nguồn
        q = PriceQuote.objects.get(ingredient__code='thit_ba_roi', kind='ai')
        self.assertEqual((q.status, q.price, q.supplier.code), ('ok', 150000, 'a'))
        self.assertEqual(get_catalog(refresh=True).ing['thit_ba_roi']['prices']['a'], 150000)
        self.assertEqual(pricing.snapshot()['stats']['web'], 2)

    def test_live_out_of_range_goes_to_review_and_can_be_approved(self):
        name = Catalog.from_seed().ing['thit_ba_roi']['name']
        fake = fake_for([(name, 'cooponline.vn', 'https://cooponline.vn/ba-roi', 'Thịt ba rọi 900.000đ/kg', {'found': True, 'price_vnd': 900000, 'per_quantity': 1, 'per_unit': 'kg'})])
        self.client.force_login(self.staff)
        with mock.patch('apps.ai.provider.is_live', return_value=True), mock.patch('apps.ai.provider.get_provider', return_value=fake):
            self.client.post('/quan-ly-gia/lam-moi/', {'scope': 'missing', 'limit': '100', 'mode': 'auto', 'sup': ['b']})
        q = PriceQuote.objects.get(ingredient__code='thit_ba_roi', kind='ai')
        self.assertEqual(q.status, 'review')                                          # lệch 6 lần giá tham chiếu: chờ xác nhận
        self.assertNotEqual(get_catalog(refresh=True).ing['thit_ba_roi']['prices']['b'], 900000)
        self.assertContains(self.client.get('/quan-ly-gia/cho-duyet/'), '900.000đ')
        self.client.post('/quan-ly-gia/cho-duyet/', {'q': [q.pk], 'act': 'approve'})
        q.refresh_from_db()
        self.assertEqual((q.status, q.reviewed_by), ('ok', self.staff))
        self.assertEqual(get_catalog(refresh=True).ing['thit_ba_roi']['prices']['b'], 900000)
        self.client.post('/quan-ly-gia/cho-duyet/', {'q': [q.pk], 'act': 'reject'})
        self.assertNotEqual(get_catalog(refresh=True).ing['thit_ba_roi']['prices']['b'], 900000)

    def test_review_mode_sends_everything_to_queue(self):
        name = Catalog.from_seed().ing['gao']['name']
        fake = fake_for([(name, 'winmart.vn', 'https://winmart.vn/gao', 'Gạo 22.000đ/kg', {'found': True, 'price_vnd': 22000, 'per_quantity': 1, 'per_unit': 'kg'})])
        self.client.force_login(self.staff)
        with mock.patch('apps.ai.provider.is_live', return_value=True), mock.patch('apps.ai.provider.get_provider', return_value=fake):
            self.client.post('/quan-ly-gia/lam-moi/', {'scope': 'missing', 'limit': '100', 'mode': 'review', 'sup': ['c']})
        self.assertEqual(PriceQuote.objects.get(ingredient__code='gao', kind='ai').status, 'review')

    def test_mock_mode_never_pretends_to_be_web(self):
        self.client.force_login(self.staff)
        self.client.post('/quan-ly-gia/lam-moi/', {'scope': 'missing', 'limit': '4', 'mode': 'auto', 'sup': ['a']})
        self.assertFalse(PriceQuote.objects.filter(kind='ai').exists())
        self.assertEqual(pricing.snapshot()['stats']['web'], 0)
        out = StringIO()
        call_command('refresh_prices', stdout=out)
        self.assertIn('Chưa có DEEPSEEK_API_KEY', out.getvalue())

    # ------------------------------------------------------------- nhập tay, nguồn, cài đặt
    def test_manual_quote_counts_as_web_and_is_used(self):
        self.client.force_login(self.staff)
        r = self.client.post('/quan-ly-gia/nguyen-lieu/gao/', {'act': 'manual', 'sup': 'd', 'price': '19.500', 'on': date.today().isoformat(), 'url': 'https://example.com/cho', 'note': 'đi chợ'})
        self.assertEqual(r.status_code, 302)
        q = PriceQuote.objects.get(ingredient__code='gao', kind='manual')
        self.assertEqual((q.price, q.status, q.reviewed_by), (19500, 'ok', self.staff))
        self.assertEqual(get_catalog(refresh=True).ing['gao']['prices']['d'], 19500)
        self.assertContains(self.client.get('/quan-ly-gia/nguyen-lieu/gao/'), '19.500đ')
        self.client.post('/quan-ly-gia/nguyen-lieu/gao/', {'act': 'manual', 'sup': 'a', 'price': '0'})
        self.assertEqual(PriceQuote.objects.filter(kind='manual').count(), 1)          # giá 0 bị từ chối

    def test_sources_and_settings(self):
        self.client.force_login(self.staff)
        sup = Supplier.objects.get(code='b')
        self.client.post('/quan-ly-gia/nguon/', {'act': 'supplier', 'id': sup.pk, 'name': 'Co.opmart', 'site': 'https://www.cooponline.vn/trang', 'online': 'on', 'active': 'on', 'commission': '7,5', 'cart_url': ''})
        sup.refresh_from_db()
        self.assertEqual((sup.site, float(sup.commission_rate)), ('cooponline.vn', 0.075))
        self.client.post('/quan-ly-gia/nguon/', {'act': 'supplier', 'id': sup.pk, 'name': 'Co.opmart', 'site': 'cooponline.vn', 'commission': '90'})
        sup.refresh_from_db()
        self.assertEqual(float(sup.commission_rate), 0.3)                              # chặn tỉ lệ vô lý
        self.assertFalse(sup.active)
        self.client.post('/quan-ly-gia/nguon/', {'act': 'new_supplier', 'name': 'Siêu thị Mới', 'site': 'sieuthimoi.vn'})
        self.assertEqual(Supplier.objects.get(name='Siêu thị Mới').code, 'e')
        self.client.post('/quan-ly-gia/nguon/', {'act': 'settings', 'min_ratio': '0.5', 'max_ratio': '2', 'stale_days': '3', 'batch_limit': '40'})
        ps = PriceSettings.get()
        self.assertEqual((ps.min_ratio, ps.max_ratio, ps.stale_days, ps.batch_limit, ps.auto_apply), (0.5, 2.0, 3, 40, False))

    def test_demo_admin_login(self):
        call_command('seed_demo', verbosity=0)
        self.assertEqual(self.client.post('/dung-thu/admin/')['Location'], '/quan-ly-gia/')
        self.assertContains(self.client.get('/quan-ly-gia/'), 'Bảng phủ giá')


class GenericFakeAI:
    """Giả lập DeepSeek cho mọi sản phẩm: trang nào cũng ghi giá 150.000đ/kg."""
    live = True

    def __init__(self):
        self.usage = provider.Usage()
        self.queries = []

    def search(self, query, limit=5, domains=None, **kw):
        self.queries.append((query, domains))
        domain = domains[0]
        self.usage.search_calls += 1
        return [provider.Page(url=f'https://www.{domain}/san-pham/{abs(hash(query)) % 9999}', title='Trang sản phẩm')]

    def fetch(self, url, max_chars=None, **kw):
        self.usage.fetch_calls += 1
        return provider.Page(url=url, title='Trang sản phẩm', text='Giá bán 150.000đ/kg, giao hàng toàn quốc')

    def chat_json(self, messages, **kw):
        return {'found': True, 'price_vnd': 150000, 'per_quantity': 1, 'per_unit': 'kg'}


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class PlanPriceLookup(TestCase):
    """Nút "Tìm giá trên web" trong danh sách đi chợ của người dùng."""

    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.user = User.objects.create_user('kh3', 'kh3@example.com', 'pw-Test-12345')

    def setUp(self):
        reset_cache()

    def _plan(self):
        from apps.planner.models import PlanRecord
        from apps.planner.tests.test_flows import AJAX, form
        self.client.force_login(self.user)
        self.client.post('/lap-thuc-don/chay/', form(), **AJAX)
        return PlanRecord.objects.filter(user=self.user).first()

    def test_compare_form_replaces_the_old_price_button_in_the_shopping_tab(self):
        """Tab Đi chợ chỉ còn một chỗ tìm giá (so sánh nhiều nơi bán). Đường dẫn tìm giá theo thực đơn vẫn dùng được để gọi trực tiếp."""
        rec = self._plan()
        html = self.client.get(f'/lap-thuc-don/{rec.pk}/ket-qua/').content.decode()
        self.assertIn(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', html)
        self.assertNotIn(f'/tro-ly-ai/tim-gia/thuc-don/{rec.pk}/', html)

    def test_mock_mode_labels_results(self):
        from apps.ai.models import AIJob
        rec = self._plan()
        r = self.client.post(f'/tro-ly-ai/tim-gia/thuc-don/{rec.pk}/')
        self.assertContains(r, 'Dữ liệu mẫu')
        job = AIJob.objects.get(kind='price_refresh')
        self.assertEqual(job.params['plan'], rec.pk)
        pairs = job.params['pairs']
        self.assertTrue(0 < len(pairs) <= 16)
        self.assertEqual({sid for _c, sid in pairs} - {'a', 'b', 'c'}, set())          # chỉ nơi bán có website và giao online
        self.assertTrue(all(q['mock'] for q in job.result['quotes']))

    def test_live_pipeline_uses_site_operator_and_updates_plan_prices(self):
        from apps.ai.models import AIJob
        rec = self._plan()
        fake = GenericFakeAI()
        with mock.patch('apps.ai.provider.is_live', return_value=True), mock.patch('apps.ai.provider.get_provider', return_value=fake):
            r = self.client.post(f'/tro-ly-ai/tim-gia/thuc-don/{rec.pk}/')
        self.assertContains(r, 'chi phí ước tính')
        job = AIJob.objects.get(kind='price_refresh')
        self.assertEqual(job.status, 'done')
        self.assertTrue(all(q.endswith(' giá') and len(q) <= 128 and len(d) == 1 for q, d in fake.queries))   # tên miền truyền bằng tham số domains
        self.assertTrue(job.result['quotes'])
        self.assertTrue(all(q['url'].startswith('https://www.') and not q['mock'] for q in job.result['quotes']))
        self.assertTrue(any(q['status'] == 'ok' for q in job.result['quotes']))
        from apps.planner import services
        before = services.report_for(rec)['ev']['totals']['purchase']
        self.client.post(f'/tro-ly-ai/viec/{job.pk}/ap-dung/')                           # DEMO_MODE: áp dụng ngay
        self.assertTrue(PriceQuote.objects.filter(kind='ai', status='ok').exists())
        rec.refresh_from_db()
        after = services.report_for(rec)['ev']['totals']['purchase']
        self.assertNotEqual(before, after)                                                # giá mới có nguồn web làm đổi tiền đi chợ
        self.assertEqual(self.client.post(f'/lap-thuc-don/{rec.pk}/ket-qua/').status_code, 200)   # "Tính lại thực đơn với giá mới"

    def test_quota_applies(self):
        rec = self._plan()
        for _ in range(3):
            self.client.post(f'/tro-ly-ai/tim-gia/thuc-don/{rec.pk}/')
        self.assertContains(self.client.post(f'/tro-ly-ai/tim-gia/thuc-don/{rec.pk}/'), 'đã dùng hết 3 lượt')
