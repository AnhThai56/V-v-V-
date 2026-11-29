"""So giá nhiều nơi bán, vòng sửa sau khi dùng thử như người dùng: chạy song song, hiện tiến độ, không chạy trùng, tính tiền theo gói thực mua,
không thử lại công cụ đã báo lỗi."""
import time
from unittest import mock

from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import TestCase, override_settings

from apps.ai import provider, services
from apps.ai.models import AIJob
from apps.ai.tests.test_compare import BHX, CompareBase, Shelf, product
from apps.catalog.catalog import get_catalog, reset_cache
from apps.planner.models import PlanRecord
from apps.planner.tests.test_flows import AJAX, form

from django.contrib.auth import get_user_model

User = get_user_model()
SHOP = 'https://cooponline.vn'


class SlowShelf(Shelf):
    """Mỗi lần tìm và đọc trang mất một lúc như mạng thật; ghi lại số luồng chạy cùng lúc."""

    def __init__(self, delay=0.15, **kw):
        super().__init__(**kw)
        self.delay, self.running, self.peak = delay, 0, 0

    def _busy(self):
        self.running += 1
        self.peak = max(self.peak, self.running)
        time.sleep(self.delay)
        self.running -= 1

    def search(self, query, limit=5, domains=None, **kw):
        self._busy()
        return super().search(query, limit=limit, domains=domains, **kw)

    def fetch(self, url, max_chars=None, **kw):
        self._busy()
        return super().fetch(url, max_chars, **kw)


def one_product_shop(domain, url, price=145000):
    page = f'Thịt ba rọi heo {price:,}đ/kg'.replace(',', '.')
    return ({domain: [(url, 'Ba rọi heo')]}, {url: page}, {url: {'page_type': 'product', 'products': [product('Thịt ba rọi heo', price, 1, 'kg')]}})


class Parallel(CompareBase):
    def test_pairs_run_at_the_same_time_and_progress_is_saved(self):
        h1, p1, e1 = one_product_shop('bachhoaxanh.com', BHX + '/thit-heo/ba-roi-a')
        h2, p2, e2 = one_product_shop('cooponline.vn', SHOP + '/thit-ba-roi-b--s1', 139000)
        ai = SlowShelf(hits={**h1, **h2}, pages={**p1, **p2}, extract={**e1, **e2})
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={
            'items': [{'id': 'thit_ba_roi', 'buy': 1000}, {'id': 'thit_ba_roi', 'buy': 500}], 'suppliers': ['a', 'b'], 'budget_calls': 60})
        t0 = time.monotonic()
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        took = time.monotonic() - t0
        sequential = 4 * 2 * ai.delay                                                   # 4 cặp, mỗi cặp 1 lần tìm và 1 lần đọc
        self.assertLess(took, 0.7 * sequential)                                         # nếu chạy tuần tự sẽ không thể nhanh vậy
        self.assertGreaterEqual(ai.peak, 3)
        self.assertEqual(job.params['progress'], [4, 4])
        self.assertEqual(len(res['compare']['items']), 2)

    def test_results_keep_the_order_of_the_shopping_list_even_when_pairs_finish_out_of_order(self):
        h, p, e = one_product_shop('bachhoaxanh.com', BHX + '/thit-heo/ba-roi-a')
        ai = Shelf(hits=h, pages=p, extract=e)
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={
            'items': [{'id': 'thit_ba_roi', 'buy': 1000}, {'id': 'thit_ba_roi', 'buy': 500}, {'id': 'thit_ba_roi', 'buy': 250}], 'suppliers': ['a'], 'budget_calls': 60})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        self.assertEqual([it['buy'] for it in res['compare']['items']], [1000, 500, 250])


class PackAware(CompareBase):
    """Mua dầu ăn 1 lít: chai 2 lít rẻ hơn theo đơn giá nhưng phải trả 107.000đ; chai 1 lít chỉ 55.000đ. 'Rẻ nhất' là số tiền thật phải trả."""

    OIL = SHOP + '/dau-an--s9'

    def run_oil(self, products, buy=1000, text=None):
        page = text or ' '.join(f'{p["name"]} {p["price_vnd"]:,}đ.'.replace(',', '.') for p in products)
        ai = Shelf(hits={'cooponline.vn': [(self.OIL, 'Dầu ăn')]}, pages={self.OIL: page}, extract={self.OIL: {'page_type': 'listing', 'products': products}},
                   judge=lambda listing: {'keep': [x['i'] for x in listing]})
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'dau_an', 'buy': buy}], 'suppliers': ['b'], 'budget_calls': 60})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        return res, ai

    def test_smaller_bottle_wins_when_the_big_one_costs_more_to_walk_out_with(self):
        big = {**product('Dầu đậu nành 2 lít', 107000, 2, 'lít'), 'fixed_pack': True}
        small = {**product('Dầu đậu nành 1 lít', 55000, 1, 'lít'), 'fixed_pack': True}
        res, _ = self.run_oil([big, small])
        it = res['compare']['items'][0]
        by = {c['name']: c for c in it['cands']}
        self.assertLess(by['Dầu đậu nành 2 lít']['price'], by['Dầu đậu nành 1 lít']['price'])      # đơn giá chai lớn rẻ hơn
        self.assertEqual((by['Dầu đậu nành 2 lít']['spend'], by['Dầu đậu nành 2 lít']['packs']), (107000, 1))
        self.assertEqual(by['Dầu đậu nành 2 lít']['leftover'], 1000)                                # dư 1 lít
        self.assertEqual(it['pick']['name'], 'Dầu đậu nành 1 lít')
        self.assertEqual((it['est_cost'], it['pick']['packs']), (55000, 1))

    def test_bigger_need_rounds_up_to_whole_packs(self):
        small = {**product('Dầu đậu nành 1 lít', 55000, 1, 'lít'), 'fixed_pack': True}
        res, _ = self.run_oil([small], buy=1500)
        it = res['compare']['items'][0]
        self.assertEqual((it['pick']['packs'], it['est_cost'], it['pick']['leftover']), (2, 110000, 500))
        self.assertEqual(it['pick']['leftover_text'], services.fmt.qty(get_catalog().ing['dau_an'], 500))

    def test_loose_goods_are_charged_for_exactly_what_is_needed(self):
        loose = {**product('Dầu rót lẻ theo lít', 50000, 1, 'lít'), 'fixed_pack': False}
        res, _ = self.run_oil([loose], buy=1500)
        it = res['compare']['items'][0]
        self.assertEqual((it['pick']['packs'], it['est_cost']), (0, 75000))                        # 1,5 lít x 50.000đ, không làm tròn gói

    def test_ambiguous_container_units_never_guess_the_pack_size(self):
        """Trứng tính theo quả; sản phẩm ghi "1 hộp" thì không biết hộp có bao nhiêu quả: không đoán cỡ gói, dùng đơn giá."""
        url = SHOP + '/trung-ga--s7'
        ext = {**product('Trứng gà hộp', 3500, 1, 'hộp'), 'fixed_pack': True}
        ai = Shelf(hits={'cooponline.vn': [(url, 'Trứng gà')]}, pages={url: 'Trứng gà hộp 3.500đ.'}, extract={url: {'page_type': 'product', 'products': [ext]}})
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'trung_ga', 'buy': 10}], 'suppliers': ['b'], 'budget_calls': 60})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        it = res['compare']['items'][0]
        self.assertEqual((it['pick']['packs'], it['est_cost']), (0, 35000))

    def test_pack_math_helpers(self):
        ing = get_catalog().ing['dau_an']
        self.assertEqual(services._pack_base(ing, 2, 'lít'), 2000)
        self.assertEqual(services._pack_base(ing, 500, 'ml'), 500)
        self.assertIsNone(services._pack_base(ing, 1, 'chai'))
        self.assertIsNone(services._pack_base(ing, -1, 'lít'))
        eggs = get_catalog().ing['trung_ga']
        self.assertEqual(services._pack_base(eggs, 10, 'quả'), 10)
        self.assertEqual(services._pack_base(eggs, 1, 'vỉ'), 10)


class NoRetryOnBrokenReader(CompareBase):
    """Bách Hóa Xanh: DeepSeek Fetch luôn 404. Sau 2 lần thất bại thì thôi, không phí thêm lượt gọi và thời gian cho từng trang."""

    def test_stops_asking_the_other_reader_after_two_failures_on_the_same_site(self):
        urls = [BHX + f'/thit-heo/ba-roi-{i}' for i in range(4)]
        footer = 'Miễn phí giao hàng đơn từ 200.000 VNĐ. Hotline 1900 5555 68. Địa chỉ trụ sở.'

        class Broken(Shelf):
            alt_failed = {}

            def __init__(self):
                super().__init__(hits={'bachhoaxanh.com': [(u, 'Ba rọi heo') for u in urls]}, pages={}, extract={})
                self.alt_calls, self.learned = [], []

            def fetch(self, url, max_chars=None, min_chars=0, skip=()):
                if 'tavily' in skip:
                    self.alt_calls.append(url)
                    raise provider.PageError('Không đọc được trang (404).')
                return provider.Page(url=url, title='SP', text=footer, engine='tavily')

            def chat_json(self, messages, **kw):
                return {'page_type': 'product', 'products': []}

            def learn(self, url, engine):
                self.learned.append(url)
        ai = Broken()
        ai.alt_failed = {}
        job = AIJob.objects.create(user=self.user, kind='price_compare', params={'items': [{'id': 'thit_ba_roi', 'buy': 1000}], 'suppliers': ['a'], 'budget_calls': 60})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            res, _ = services.run_price_compare(job, get_catalog())
        self.assertEqual(len(ai.alt_calls), 2)                                          # đọc 3 trang nhưng chỉ thử công cụ kia 2 lần rồi thôi
        self.assertEqual(ai.learned, [])
        self.assertEqual(res['compare']['items'], [])


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class UserFacingBits(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.user = User.objects.create_user('nd1', 'nd1@example.com', 'pw-Test-12345')

    def setUp(self):
        reset_cache()

    def make_plan(self):
        self.client.force_login(self.user)
        self.client.post('/lap-thuc-don/chay/', form(members=1), **AJAX)
        return PlanRecord.objects.filter(user=self.user).first()

    def test_running_job_shows_progress_and_an_honest_time_estimate(self):
        rec = self.make_plan()
        job = AIJob.objects.create(user=self.user, kind='price_compare', status='running', params={'plan': rec.pk, 'progress': [3, 10]})
        html = render_to_string('ai/_job.html', {'job': job, 'can_approve': False, 'applied': False})
        self.assertIn('<progress max="10" value="3"', html)
        self.assertIn('Đã xong 3/10 lượt tìm', html)
        self.assertIn('khoảng 1 phút', html)
        self.assertNotIn('vài chục giây', html)
        job.params = {'plan': rec.pk, 'progress': [10, 10]}
        self.assertIn('Đang lọc và chọn rẻ nhất', render_to_string('ai/_job.html', {'job': job, 'can_approve': False, 'applied': False}))

    def test_clicking_again_while_a_comparison_runs_shows_the_same_job_and_costs_nothing_more(self):
        rec = self.make_plan()
        running = AIJob.objects.create(user=self.user, kind='price_compare', status='running', params={'plan': rec.pk, 'progress': [1, 5]})
        left = services.usage.quota(self.user, 'ai_lookup').left
        r = self.client.post(f'/tro-ly-ai/so-sanh/thuc-don/{rec.pk}/', {'sup': ['a', 'b']}, **AJAX)
        self.assertEqual(AIJob.objects.filter(kind='price_compare').count(), 1)
        self.assertContains(r, f'job-{running.pk}')
        self.assertContains(r, 'Đã xong 1/5')
        self.assertEqual(services.usage.quota(self.user, 'ai_lookup').left, left)

    def test_old_price_panel_is_gone_and_new_plan_explains_where_the_old_result_went(self):
        rec = self.make_plan()
        self.client.post('/lap-thuc-don/chay/', {**form(members=1), 'ai_auto': 'on', 'ai_sup': ['a']}, **AJAX)
        rec2 = PlanRecord.objects.filter(user=self.user).first()
        r = self.client.post(f'/lap-thuc-don/{rec2.pk}/phuong-an-khac/', {}, **AJAX)
        html = r.content.decode()
        self.assertNotIn('Giá mới nhất trên web', html)
        self.assertIn('So sánh và chọn rẻ nhất', html)
        self.assertIn('Phương án này chưa được so giá', html)

    def test_recipe_card_shows_ingredient_names_not_codes(self):
        self.client.force_login(self.user)
        r = self.client.post('/tro-ly-ai/tim-cong-thuc/', {'query': 'canh chua cá'}, **AJAX)
        self.assertContains(r, 'Cá basa phi lê')
        self.assertNotContains(r, 'ca_basa')
