"""So sánh sản phẩm ở nhiều nơi bán: AI đọc và lọc sai loại hàng, code đổi đơn giá, kiểm tra số có trong trang và chọn rẻ nhất.

Dùng nhà cung cấp AI giả (có sẵn trang, câu trả lời của mô hình theo từng đường dẫn) nên không gọi mạng thật.
"""
import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.ai import provider, services
from apps.ai.models import AIJob
from apps.catalog.catalog import get_catalog, reset_cache
from apps.catalog.models import PriceQuote, PriceSettings
from apps.planner.models import PlanRecord
from apps.planner.tests.test_flows import AJAX, form

User = get_user_model()
BHX, COOP = 'https://www.bachhoaxanh.com', 'https://cooponline.vn'
BHX_PRODUCT, BHX_LIST = BHX + '/thit-heo/thit-ba-roi-heo-khay-500g', BHX + '/thit-heo'
COOP_PRODUCT = COOP + '/thit-ba-roi-heo-nam-phong--s1'


def product(name, price, qty, unit, text=None):
    return {'name': name, 'brand': '', 'price_vnd': price, 'per_quantity': qty, 'per_unit': unit, 'price_text': text or f'{price:,}đ'.replace(',', '.')}


PAGES = {
    BHX_PRODUCT: 'Thịt ba rọi heo khay 500g. Giá 72.500đ. Giao trong ngày.',
    BHX_LIST: 'Thịt ba rọi heo CP 1kg 139.000đ. Ba rọi heo tẩm ướp BBQ khay 300g 54.000đ. Thịt ba rọi bò Mỹ khay 250g 98.000đ.',
    COOP_PRODUCT: 'Thịt ba rọi heo Nam Phong 135.000đ/kg. Ba rọi heo vụn 20.000đ/kg.',
}
EXTRACT = {
    BHX_PRODUCT: {'page_type': 'product', 'products': [product('Thịt ba rọi heo khay 500g', 72500, 500, 'g')]},
    BHX_LIST: {'page_type': 'listing', 'products': [product('Thịt ba rọi heo CP 1kg', 139000, 1, 'kg'), product('Ba rọi heo tẩm ướp BBQ khay 300g', 54000, 300, 'g'),
                                                    product('Thịt ba rọi bò Mỹ khay 250g', 98000, 250, 'g')]},
    COOP_PRODUCT: {'page_type': 'product', 'products': [product('Thịt ba rọi heo Nam Phong', 135000, 1, 'kg'), product('Ba rọi heo vụn', 20000, 1, 'kg'),
                                                        product('Ba rọi heo siêu rẻ', 99000, 1, 'kg', '99.000đ')]},      # 99.000đ không có trong trang: mô hình bịa
}
HITS = {'bachhoaxanh.com': [(BHX_PRODUCT, 'Ba rọi heo khay 500g'), (BHX_LIST, 'Thịt heo')], 'cooponline.vn': [(COOP_PRODUCT, 'Ba rọi heo Nam Phong')]}


def honest_judge(listing):
    keep = [x['i'] for x in listing if 'tẩm ướp' not in x['tên'] and 'bò' not in x['tên'].lower()]
    return {'keep': keep, 'drop': [{'i': x['i'], 'why': 'đã tẩm ướp' if 'tẩm' in x['tên'] else 'khác loài'} for x in listing if x['i'] not in keep],
            'best': 0}                                                     # mô hình lỡ nói "best": chương trình phải phớt lờ


class Shelf:
    """Nhà cung cấp AI giả: có cửa hàng, trang, và câu trả lời của mô hình đọc trang và lọc."""
    live = True

    def __init__(self, hits=HITS, pages=PAGES, extract=EXTRACT, judge=honest_judge, judge_error=None, fatal=()):
        self.hits, self.pages, self.extract, self.judge, self.judge_error, self.fatal = hits, pages, extract, judge, judge_error, set(fatal)
        self.usage = provider.Usage()
        self.judge_calls, self.fetched = [], []

    def search(self, query, limit=5, domains=None, **kw):
        if domains[0] in self.fatal:
            raise provider.FatalAIError('Hết số dư.')
        self.usage.search_calls += 1
        return [provider.Page(url=u, title=t) for u, t in self.hits.get(domains[0], [])]

    def fetch(self, url, max_chars=None, **kw):
        self.fetched.append(url)
        if url not in self.pages:
            raise provider.PageError('Không đọc được trang (404).')
        self.usage.fetch_calls += 1
        return provider.Page(url=url, title='Trang ' + url[-14:], text=self.pages[url])

    def chat_json(self, messages, **kw):
        system, user = messages[0]['content'], messages[-1]['content']
        if system == services.COMPARE_SYSTEM:
            return self.extract[user.split('Trang: ')[1].split('\n')[0]]
        assert system == services.JUDGE_SYSTEM, 'lời nhắc lạ'
        listing = json.loads(user.split('Danh sách:\n')[1])
        self.judge_calls.append(listing)
        if self.judge_error:
            raise self.judge_error
        return self.judge(listing)


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class CompareBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.user = User.objects.create_user('nv8', 'nv8@example.com', 'pw-Test-12345', is_staff=True)

    def setUp(self):
        reset_cache()
        PriceSettings.objects.update_or_create(pk=1, defaults={'batch_limit': 200})

    def run_compare(self, ai, sups=('a', 'b'), buy=1000):
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'thit_ba_roi', 'buy': buy}], 'suppliers': list(sups), 'budget_calls': 60})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            result, _ = services.run_price_compare(job, get_catalog())
        return result

    def item(self, result):
        return result['compare']['items'][0]


class CompareEngine(CompareBase):
    def test_ai_filters_wrong_products_and_code_picks_the_cheapest(self):
        ai = Shelf()
        res = self.run_compare(ai)
        it = self.item(res)
        by_name = {c['name']: c for c in it['cands']}
        self.assertNotIn('Ba rọi heo siêu rẻ', by_name)                                 # số 99.000đ không có trong trang: bị bỏ hẳn
        self.assertFalse(by_name['Ba rọi heo vụn']['kept'])
        self.assertIn('lệch', by_name['Ba rọi heo vụn']['why'])                         # 20.000đ/kg: quá thấp so với giá tham chiếu, không cần hỏi AI
        self.assertEqual(by_name['Ba rọi heo tẩm ướp BBQ khay 300g']['why'], 'AI loại: đã tẩm ướp')
        self.assertEqual(by_name['Thịt ba rọi bò Mỹ khay 250g']['why'], 'AI loại: khác loài')
        self.assertEqual(len(ai.judge_calls), 1)
        self.assertNotIn('Ba rọi heo vụn', [x['tên'] for x in ai.judge_calls[0]])       # sản phẩm ngoài khoảng giá không đưa cho mô hình
        pick = it['pick']
        self.assertEqual((pick['supplier'], pick['name'], pick['price']), ('Co.opmart', 'Thịt ba rọi heo Nam Phong', 135000))       # code chọn, bỏ qua "best": 0
        self.assertEqual(by_name['Thịt ba rọi heo khay 500g']['price'], 145000)         # 72.500đ / 500 g đổi về đồng trên kg
        self.assertEqual((it['judge'], it['est_cost'], it['ref_cost']), ('ai', 135000, 140500))
        c = res['compare']
        self.assertEqual((c['est_total'], c['ref_total'], c['saving'], c['found']), (135000, 140500, 5500, 1))
        self.assertEqual([(g['label'], g['items']) for g in c['groups']], [('Co.opmart', ['Thịt ba rọi heo'])])

    def test_quotes_are_the_cheapest_kept_product_of_each_store(self):
        res = self.run_compare(Shelf())
        q = {x['sid']: x for x in res['quotes']}
        self.assertEqual({k: v['price'] for k, v in q.items()}, {'a': 139000, 'b': 135000})
        self.assertEqual({v['status'] for v in q.values()}, {'ok'})
        self.assertTrue(all(v['url'] and not v['mock'] for v in q.values()))
        self.assertIn('Rẻ nhất trong', q['a']['note'])

    def test_est_cost_follows_the_quantity_to_buy(self):
        res = self.run_compare(Shelf(), buy=1500)
        self.assertEqual(self.item(res)['est_cost'], 202500)                            # 135.000đ/kg x 1,5 kg

    def test_judge_failure_keeps_everything_and_asks_for_confirmation(self):
        for err in (provider.AIError('mô hình lỗi'), None):
            ai = Shelf(judge_error=err, judge=lambda listing: {'keep': []}) if err is None else Shelf(judge_error=err)
            res = self.run_compare(ai)
            it = self.item(res)
            self.assertEqual(it['judge'], 'fallback')
            self.assertTrue(all(c['kept'] for c in it['cands'] if 'vụn' not in c['name']))   # chỉ còn loại theo khoảng giá
            self.assertEqual(it['pick']['price'], 135000)                                # vẫn là code chọn rẻ nhất
            self.assertEqual({x['status'] for x in res['quotes']}, {'review'})
            self.assertIn('cần xác nhận', res['quotes'][0]['note'])

    def test_unusually_low_unit_price_is_never_picked_as_cheapest(self):
        """Trang Co.opmart thật ghi 74.000đ cho 'Thịt ba rọi heo kg' (ô đơn vị để trống) trong khi các sản phẩm khác 203-226 nghìn/kg: nghi nhầm đơn vị."""
        page = 'Ba rọi TD 74.000đ. Ba rọi Vissan 203.000đ. Ba rọi NP 225.000đ. Ba rọi Meat Deli 226.900đ.'
        ext = {'page_type': 'listing', 'products': [product('Thịt ba rọi heo kg - TD', 74000, 1, 'kg'), product('Thịt ba rọi heo Vissan kg', 203000, 1, 'kg'),
                                                    product('Thịt ba rọi heo kg - NP', 225000, 1, 'kg'), product('Ba rọi heo Meat Deli', 226900, 1, 'kg')]}
        ai = Shelf(hits={'cooponline.vn': [(COOP_PRODUCT, 'Ba rọi heo')]}, pages={COOP_PRODUCT: page}, extract={COOP_PRODUCT: ext}, judge=lambda listing: {'keep': [x['i'] for x in listing]})
        res = self.run_compare(ai, sups=('b',))
        it = self.item(res)
        by_name = {c['name']: c for c in it['cands']}
        self.assertTrue(by_name['Thịt ba rọi heo kg - TD']['suspect'])
        self.assertIn('nhầm đơn vị', by_name['Thịt ba rọi heo kg - TD']['why'])
        self.assertEqual(it['pick']['price'], 203000)                                   # rẻ nhất trong các giá đáng tin, không phải 74.000
        self.assertEqual([x['price'] for x in res['quotes']], [203000])                 # và giá nghi sai cũng không được ghi vào bảng giá
        self.assertTrue(all('đơn giá' in x for x in ai.judge_calls[0]))                 # mô hình lọc thấy cả đơn giá để tự phát hiện bất thường

    def test_single_product_does_not_call_the_judge(self):
        ai = Shelf(hits={'cooponline.vn': HITS['cooponline.vn']}, extract={COOP_PRODUCT: {'page_type': 'product', 'products': [product('Thịt ba rọi heo Nam Phong', 135000, 1, 'kg')]}})
        res = self.run_compare(ai, sups=('b',))
        self.assertEqual((self.item(res)['judge'], ai.judge_calls), ('single', []))

    def test_article_pages_and_unreadable_pages_give_a_clear_message(self):
        ai = Shelf(extract={**EXTRACT, COOP_PRODUCT: {'page_type': 'article', 'products': []}}, pages={BHX_PRODUCT: PAGES[BHX_PRODUCT]},
                   hits={'bachhoaxanh.com': [(BHX_PRODUCT, 'x')], 'cooponline.vn': HITS['cooponline.vn']})
        ai.extract[BHX_PRODUCT] = {'page_type': 'product', 'products': []}
        res = self.run_compare(ai)
        self.assertEqual(res['compare']['items'], [])
        self.assertTrue(any('không có sản phẩm nào dùng được' in e for e in res['errors']))
        self.assertTrue(any('Co.opmart' in e and '404' in e for e in res['errors']))

    def test_no_pages_found_is_reported_per_store(self):
        res = self.run_compare(Shelf(hits={}))
        self.assertEqual((res['compare']['items'], res['quotes']), ([], []))
        self.assertTrue(any('Bách Hóa Xanh' in e and 'không tìm thấy' in e for e in res['errors']))

    def test_fatal_error_stops_the_run_but_keeps_what_was_found(self):
        res = self.run_compare(Shelf(fatal=['cooponline.vn']))
        self.assertEqual(len(res['compare']['items']), 1)                               # kết quả của nơi bán đầu vẫn giữ
        self.assertEqual({c['supplier'] for c in self.item(res)['cands']}, {'Bách Hóa Xanh'})
        self.assertTrue(any('Hết số dư' in e for e in res['errors']))

    def test_call_budget_is_respected(self):
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'thit_ba_roi', 'buy': 1000}, {'id': 'rau_muong', 'buy': 500}],
                                                                                'suppliers': ['a', 'b'], 'budget_calls': 2})
        ai = Shelf()
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        self.assertLessEqual(ai.usage.search_calls + ai.usage.fetch_calls, 3)           # dừng ngay khi chạm giới hạn, không đọc hết
        self.assertTrue(any('giới hạn' in e for e in res['errors']))

    def test_own_domains_are_compared_but_cannot_become_catalog_quotes(self):
        own = 'https://cho.example.vn/ba-roi-heo-1'
        page = 'Ba rọi heo ta 128.000đ/kg'
        ai = Shelf(hits={'cho.example.vn': [(own, 'Ba rọi heo ta')]}, pages={own: page}, extract={own: {'page_type': 'product', 'products': [product('Ba rọi heo ta', 128000, 1, 'kg')]}})
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'thit_ba_roi', 'buy': 1000}], 'suppliers': [], 'domains': ['cho.example.vn']})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        self.assertEqual(self.item(res)['pick']['supplier'], 'cho.example.vn')
        self.assertEqual(res['quotes'], [])                                             # không gắn được nhà bán trong danh mục nên chỉ để xem

    def test_mock_mode_is_labelled_and_filters_the_premium_variant(self):
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'thit_ba_roi', 'buy': 1000}], 'suppliers': ['a', 'b']})
        res, _ = services.run_price_compare(job, get_catalog())                         # DEEPSEEK_API_KEY rỗng: chế độ mẫu
        it = self.item(res)
        self.assertEqual(res['mode'], 'mock')
        self.assertTrue(all('(mẫu)' in c['name'] for c in it['cands']))
        self.assertTrue(all(not c['kept'] for c in it['cands'] if 'cao cấp' in c['name']))
        self.assertNotIn('cao cấp', it['pick']['name'])
        self.assertTrue(all(q['mock'] for q in res['quotes']))


class TwoReaders(Shelf):
    """Như Shelf nhưng có hai công cụ đọc trang: Tavily chỉ lấy được chân trang (không có giá sản phẩm), DeepSeek lấy đủ (như Co.opmart thật)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.learned, self.engines_used = [], []

    def fetch(self, url, max_chars=None, min_chars=0, skip=()):
        engine = 'deepseek' if 'tavily' in skip else 'tavily'
        self.engines_used.append(engine)
        self.fetched.append(url)
        self.usage.fetch_calls += 1
        text = self.pages[url] if engine == 'deepseek' else 'Miễn phí giao hàng với đơn từ 200.000 VNĐ. Hotline 1900 5555 68. Địa chỉ trụ sở chính.'
        return provider.Page(url=url, title='Trang', text=text, engine=engine)

    def learn(self, url, engine):
        self.learned.append((url, engine))


class Eng:
    """Công cụ đọc trang giả cho Hybrid."""

    def __init__(self, name, texts):
        self.engine, self.texts, self.calls = name, texts, []

    def fetch(self, url, max_chars=None):
        self.calls.append(url)
        if url not in self.texts:
            raise provider.PageError('Không đọc được trang (404).')
        return provider.Page(url=url, text=self.texts[url], engine=self.engine)


class OtherReaderRetry(CompareBase):
    """Khi công cụ đọc trang đầu không lấy được giá sản phẩm thì thử công cụ còn lại, rồi nhớ công cụ đó cho tên miền này."""

    def test_compare_retries_with_the_other_reader_and_remembers_it(self):
        ai = TwoReaders(hits={'cooponline.vn': HITS['cooponline.vn']}, pages={COOP_PRODUCT: PAGES[COOP_PRODUCT]},
                        extract={COOP_PRODUCT: EXTRACT[COOP_PRODUCT]})
        base_extract = ai.chat_json

        def extract(messages, **kw):                                                   # trang chân trang của Tavily: mô hình không thấy sản phẩm nào
            if messages[0]['content'] == services.COMPARE_SYSTEM and 'Hotline' in messages[-1]['content']:
                return {'page_type': 'product', 'products': []}
            return base_extract(messages, **kw)
        ai.chat_json = extract
        res = self.run_compare(ai, sups=('b',))
        self.assertEqual(ai.engines_used, ['tavily', 'deepseek'])                      # đọc bằng Tavily trước, không có giá nên đọc lại bằng DeepSeek
        self.assertEqual(ai.learned, [(COOP_PRODUCT, 'deepseek')])
        self.assertEqual(self.item(res)['pick']['price'], 135000)

    def test_price_refresh_also_retries_with_the_other_reader(self):
        ai = TwoReaders(hits={'cooponline.vn': HITS['cooponline.vn']}, pages={COOP_PRODUCT: 'Thịt ba rọi heo Nam Phong 135.000đ/kg'}, extract={})
        calls = []

        def chat_json(messages, **kw):
            calls.append(messages[-1]['content'])
            if 'Hotline' in messages[-1]['content']:
                return {'found': False}
            return {'found': True, 'page_type': 'product', 'same_product': True, 'price_vnd': 135000, 'per_quantity': 1, 'per_unit': 'kg'}
        ai.chat_json = chat_json
        job = AIJob.objects.create(user=self.user, kind='price_refresh', params={'pairs': [['thit_ba_roi', 'b']], 'budget_calls': 50})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_refresh(job, get_catalog())
        self.assertEqual(ai.engines_used, ['tavily', 'deepseek'])
        self.assertEqual([(q['supplier'], q['price'], q['status']) for q in res['quotes']], [('Co.opmart', 135000, 'ok')])


class HybridReaders(TestCase):
    URL, SAME_HOST = 'https://cooponline.vn/a--s1', 'https://cooponline.vn/b--s2'
    LONG = 'x' * 600

    def hybrid(self):
        tv = Eng('tavily', {self.URL: self.LONG, self.SAME_HOST: self.LONG})
        ds = Eng('deepseek', {self.URL: self.LONG + ' giá 220,000 ₫', self.SAME_HOST: self.LONG + ' giá 80,000 ₫'})
        return provider.Hybrid(None, [tv, ds], provider.Usage()), tv, ds

    def test_default_order_and_skip(self):
        h, tv, ds = self.hybrid()
        self.assertEqual(h.fetch(self.URL, min_chars=500).engine, 'tavily')
        self.assertEqual(h.fetch(self.URL, min_chars=500, skip=('tavily',)).engine, 'deepseek')
        with self.assertRaisesMessage(provider.PageError, 'Không còn công cụ nào khác'):
            h.fetch(self.URL, skip=('tavily', 'deepseek'))

    def test_learned_reader_goes_first_for_the_same_site_only(self):
        h, tv, ds = self.hybrid()
        h.learn(self.URL, 'deepseek')
        self.assertEqual(h.fetch(self.SAME_HOST, min_chars=500).engine, 'deepseek')    # cùng tên miền (kể cả có www): công cụ đã học đi trước
        self.assertEqual(tv.calls, [])
        other = 'https://www.bachhoaxanh.com/thit-heo'
        tv.texts[other] = self.LONG
        ds.texts[other] = self.LONG
        self.assertEqual(h.fetch(other, min_chars=500).engine, 'tavily')               # tên miền khác vẫn theo thứ tự mặc định


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class CompareViews(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.free = User.objects.create_user('free2', 'f2@example.com', 'pw-Test-12345')
        cls.prem = User.objects.create_user('prem2', 'p2@example.com', 'pw-Test-12345')
        cls.prem.profile.grant_premium(30)

    def setUp(self):
        reset_cache()

    def plan(self, user):
        self.client.force_login(user)
        r = self.client.post('/lap-thuc-don/chay/', form(), **AJAX)
        return PlanRecord.objects.filter(user=user).first(), r

    def test_shop_tab_has_the_compare_form_with_store_choices(self):
        rec, r = self.plan(self.free)
        self.assertContains(r, 'AI so sánh sản phẩm, chọn rẻ nhất')
        self.assertContains(r, f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/')
        for name in ('Bách Hóa Xanh', 'Co.opmart', 'WinMart'):
            self.assertContains(r, name)
        self.assertContains(r, 'tối đa 5 món và 2 nơi bán')

    def test_free_plan_is_capped_and_told_so(self):
        rec, _ = self.plan(self.free)
        r = self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a', 'b', 'c'], 'n': '10'}, **AJAX)
        job = AIJob.objects.get(user=self.free, kind='price_compare')
        self.assertEqual(job.params['suppliers'], ['a', 'b'])
        self.assertLessEqual(len(job.params['items']), 5)
        self.assertEqual(len(job.result['compare']['providers']), 2)
        self.assertTrue(any('tối đa 2 nơi bán' in n for n in job.params['notes']))
        self.assertTrue(any('tối đa 5 món' in n for n in job.params['notes']))
        self.assertContains(r, 'Giỏ rẻ nhất AI tìm được')
        self.assertContains(r, 'Dữ liệu mẫu')

    def test_premium_can_pick_three_stores_and_more_items(self):
        rec, _ = self.plan(self.prem)
        self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a', 'b', 'c'], 'n': '10'}, **AJAX)
        job = AIJob.objects.get(user=self.prem, kind='price_compare')
        self.assertEqual(job.params['suppliers'], ['a', 'b', 'c'])
        self.assertEqual(job.params['notes'], [])
        self.assertGreater(len(job.params['items']), 5)

    def test_needs_at_least_one_store_and_counts_one_lookup(self):
        rec, _ = self.plan(self.free)
        r = self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'n': '3'}, **AJAX)
        self.assertContains(r, 'Chọn ít nhất một nơi bán')
        self.assertFalse(AIJob.objects.filter(kind='price_compare').exists())
        self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a'], 'n': '3'}, **AJAX)
        self.assertEqual(AIJob.objects.filter(kind='price_compare').count(), 1)

    def test_daily_lookup_quota_applies(self):
        rec, _ = self.plan(self.free)
        for _ in range(3):
            self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a'], 'n': '3'}, **AJAX)
        r = self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a'], 'n': '3'}, **AJAX)
        self.assertEqual(AIJob.objects.filter(kind='price_compare').count(), 3)
        self.assertNotContains(r, 'Giỏ rẻ nhất AI tìm được')

    def test_someone_elses_plan_is_not_found(self):
        rec, _ = self.plan(self.prem)
        self.client.force_login(self.free)
        r = self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a']}, **AJAX)
        self.assertEqual(r.status_code, 404)

    def test_apply_writes_the_cheapest_quote_of_each_store(self):
        rec, _ = self.plan(self.free)
        self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a', 'b'], 'n': '3'}, **AJAX)
        job = AIJob.objects.get(user=self.free, kind='price_compare')
        n_quotes = len(job.result['quotes'])
        self.assertGreater(n_quotes, 0)
        before = PriceQuote.objects.count()
        r = self.client.post(f'/tro-ly-ai/viec/{job.pk}/ap-dung/')
        self.assertEqual(r.status_code, 200)
        job.refresh_from_db()
        self.assertTrue(job.params['applied'])
        self.assertEqual(PriceQuote.objects.count() - before, n_quotes)
