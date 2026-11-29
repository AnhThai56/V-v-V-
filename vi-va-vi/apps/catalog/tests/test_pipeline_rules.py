"""Quy tắc của đường ống lấy giá rút ra từ lần thử thật: bỏ trang bài viết, chọn trang khớp tên sản phẩm, mô hình báo
"không phải trang sản phẩm" hoặc "khác loại", giá ghi ngày cũ phải chờ xác nhận."""
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings

from apps.ai import provider, services
from apps.ai.models import AIJob
from apps.catalog.catalog import get_catalog, reset_cache
from apps.catalog.models import PriceQuote, PriceSettings

User = get_user_model()
BHX = 'https://www.bachhoaxanh.com'
ARTICLE = BHX + '/kinh-nghiem-hay/gia-thit-heo-hom-nay-10-09-2024-ba-roi-115000-dong-kg-1569933'


class UrlRules(SimpleTestCase):
    def test_article_urls_are_not_product_pages(self):
        for u in (ARTICLE, BHX + '/tin-tuc/abc', 'https://x.vn/blog/thit', 'https://x.vn/cong-thuc/ba-roi-kho', BHX + '/kinh-nghiem-hay/thit-ba-chi/tag', 'https://x.vn/tag/thit'):
            self.assertTrue(services.is_article_url(u), u)
        for u in ('https://cooponline.vn/thit-ba-roi-heo-nam-phong--s250517196', 'https://winmart.vn/products/thit-ba-roi-co-da--s10323947?storeCode=1535',
                  BHX + '/thit-heo/thit-ba-roi-heo-500g'):
            self.assertFalse(services.is_article_url(u), u)

    def test_rank_prefers_matching_product_and_drops_articles(self):
        hits = [provider.Page(url=ARTICLE, title='Giá thịt heo hôm nay'),
                provider.Page(url='https://cooponline.vn/ba-roi-bo-uc-fine-food-250g--s250517137', title='Ba rọi bò Úc Fine Food 250g'),
                provider.Page(url='https://cooponline.vn/thit-ba-roi-heo-nam-phong--s250517196', title='Thịt ba rọi heo Nam Phong'),
                provider.Page(url='https://cooponline.vn/rau-muong--s1', title='Rau muống')]
        ranked = services.rank_hits('Thịt ba rọi heo', hits)
        self.assertEqual([h.url.rsplit('--', 1)[1] for h in ranked], ['s250517196', 's250517137', 's1'])      # heo trước bò; bài viết bị bỏ
        self.assertEqual(services.rank_hits('Gạo tẻ', [provider.Page(url=ARTICLE)]), [])

    def test_as_of_parsing(self):
        today = date(2026, 11, 27)
        self.assertEqual(services.parse_as_of('2026-11-20', today), date(2026, 11, 20))
        self.assertIsNone(services.parse_as_of('2027-01-01', today))          # ngày tương lai bị bỏ
        self.assertIsNone(services.parse_as_of('hôm qua', today))
        self.assertIsNone(services.parse_as_of(None, today))


class Scripted:
    """Nhà cung cấp AI giả: trả sẵn danh sách trang, nội dung và câu trả lời của mô hình theo từng đường dẫn."""
    live = True

    def __init__(self, hits, answers):
        self.hits, self.answers, self.fetched = hits, answers, []
        self.usage = provider.Usage()

    def search(self, query, limit=5, domains=None, **kw):
        self.usage.search_calls += 1
        return [provider.Page(url=u, title=t) for u, t in self.hits]

    def fetch(self, url, max_chars=None, **kw):
        self.fetched.append(url)
        self.usage.fetch_calls += 1
        return provider.Page(url=url, title='Trang ' + url[-8:], text='Giá bán 150.000đ/kg')

    def chat_json(self, messages, **kw):
        return self.answers[messages[-1]['content'].split('Trang: ')[1].split('\n')[0]]


OK = {'found': True, 'is_product_page': True, 'same_product': True, 'price_vnd': 150000, 'per_quantity': 1, 'per_unit': 'kg'}
COOP = 'https://cooponline.vn/'


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class PipelineBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.staff = User.objects.create_user('nv7', 'nv7@example.com', 'pw-Test-12345', is_staff=True)

    def setUp(self):
        reset_cache()
        PriceSettings.objects.update_or_create(pk=1, defaults={'batch_limit': 200})

    def run_job(self, ai, sid='b'):
        job = AIJob.objects.create(user=self.staff, kind='price_refresh', params={'pairs': [['thit_ba_roi', sid]], 'budget_calls': 50})
        with mock.patch('apps.ai.provider.get_provider', return_value=ai):
            result, _ = services.run_price_refresh(job, get_catalog())
        return job, result


class PipelineRules(PipelineBase):
    def test_only_articles_means_no_fetch_and_a_clear_message(self):
        ai = Scripted([(ARTICLE, 'Giá thịt heo hôm nay')], {})
        _job, res = self.run_job(ai, sid='a')
        self.assertEqual((ai.fetched, res['quotes']), ([], []))
        self.assertIn('chỉ có bài viết', res['errors'][0])

    def test_skips_wrong_product_then_uses_the_next_page(self):
        bo, heo = COOP + 'ba-roi-bo--s1', COOP + 'thit-ba-roi-heo--s2'
        ai = Scripted([(bo, 'Ba rọi bò'), (heo, 'Ba rọi heo')], {bo: {**OK, 'same_product': False}, heo: OK})
        _job, res = self.run_job(ai)
        self.assertEqual(ai.fetched, [heo])                                         # trang khớp tên (heo) được đọc trước, dừng ngay khi có giá
        self.assertEqual([(q['url'], q['status'], q['price']) for q in res['quotes']], [(heo, 'ok', 150000)])
        ai2 = Scripted([(bo, 'Ba rọi bò'), (heo, 'Ba rọi heo')], {bo: {**OK, 'same_product': False}, heo: {**OK, 'is_product_page': False}})
        _job, res = self.run_job(ai2)
        self.assertEqual(res['quotes'], [])
        self.assertEqual(len(ai2.fetched), 2)
        self.assertIn('không phải trang sản phẩm', res['errors'][0])

    def test_reads_at_most_three_pages_per_item(self):
        urls = [COOP + f'thit-ba-roi-{i}--s{i}' for i in range(6)]
        ai = Scripted([(u, 'Thịt ba rọi') for u in urls], {u: {**OK, 'same_product': False} for u in urls})
        _job, res = self.run_job(ai)
        self.assertEqual(len(ai.fetched), 3)
        self.assertEqual(res['quotes'], [])

    def test_old_price_date_goes_to_review_and_is_recorded_with_that_date(self):
        url = COOP + 'thit-ba-roi-heo--s2'
        old = (date.today() - timedelta(days=400)).isoformat()
        ai = Scripted([(url, 'Ba rọi heo')], {url: {**OK, 'as_of': old}})
        job, res = self.run_job(ai)
        q = res['quotes'][0]
        self.assertEqual((q['status'], q['on']), ('review', old))
        self.assertIn('Trang ghi giá ngày', q['note'])
        job.result = res
        job.save()
        services.apply_price_job(job, self.staff, get_catalog(), force=True)
        row = PriceQuote.objects.get(kind='ai')
        self.assertEqual((row.status, row.observed_on.isoformat()), ('review', old))      # không được dùng, và giữ đúng ngày trên trang
        self.assertNotEqual(get_catalog(refresh=True).ing['thit_ba_roi']['prices']['b'], 150000)
        recent = (date.today() - timedelta(days=5)).isoformat()
        ai2 = Scripted([(url, 'Ba rọi heo')], {url: {**OK, 'as_of': recent}})
        _job, res2 = self.run_job(ai2)
        self.assertEqual((res2['quotes'][0]['status'], res2['quotes'][0]['on']), ('ok', recent))
        ai3 = Scripted([(url, 'Ba rọi heo')], {url: {**OK, 'as_of': '2999-01-01'}})
        _job, res3 = self.run_job(ai3)
        self.assertEqual(res3['quotes'][0]['on'], date.today().isoformat())                # ngày tương lai bị bỏ, dùng hôm nay


class Flaky(Scripted):
    """Như Scripted nhưng một số đường dẫn không đọc được (404) và một số đọc được mà không có giá (giá tải bằng JavaScript)."""

    def __init__(self, hits, answers, broken=(), no_price=()):
        super().__init__(hits, answers)
        self.broken, self.no_price = set(broken), set(no_price)

    def fetch(self, url, max_chars=None, **kw):
        self.fetched.append(url)
        if url in self.broken:
            raise provider.PageError('Không đọc được trang (404).')
        self.usage.fetch_calls += 1
        if url in self.no_price:
            return provider.Page(url=url, title='SP', text='Rau muống tươi ngon, liên hệ 028.38125960 để biết thêm')
        return provider.Page(url=url, title='Danh mục', text='Ba rọi heo 1kg 150.000đ  Sườn non 1kg 129.000đ')


class HiddenPrices(PipelineBase):
    def test_text_without_a_price_never_reaches_the_model(self):
        self.assertFalse(services.has_price_text('Rau muống tươi ngon, liên hệ 028.38125960'))              # số điện thoại không phải giá
        for t in ('Giá 150.000đ/kg', 'Giá 15000 đ', '129.000', 'Chỉ 9.500₫'):
            self.assertTrue(services.has_price_text(t), t)
        page = BHX + '/thit-heo/thit-ba-roi-heo-1kg'
        ai = Flaky([(page, 'Ba rọi heo')], {}, no_price=[page, BHX + '/thit-heo'])                        # answers rỗng: gọi mô hình là KeyError
        _job, res = self.run_job(ai, sid='a')
        self.assertEqual((res['quotes'], ai.fetched), ([], [page, BHX + '/thit-heo']))                   # thử cả trang danh mục, đều không có giá
        self.assertIn('không hiển thị giá', res['errors'][0])

    def test_unreadable_product_pages_fall_back_to_the_category_page(self):
        prods = [BHX + f'/thit-heo/thit-ba-roi-heo-{i}' for i in range(5)]
        cat = BHX + '/thit-heo'
        self.assertEqual(services.parent_listing(prods[0]), cat)
        self.assertEqual(services.parent_listing(cat), '')
        ai = Flaky([(u, 'Ba rọi heo') for u in prods], {cat: {**OK, 'page_type': 'listing'}}, broken=prods)
        _job, res = self.run_job(ai, sid='a')
        self.assertEqual(ai.fetched, prods + [cat])                         # 5 trang lỗi không tính vào 3 trang đã đọc; cuối cùng thử trang danh mục
        q = res['quotes'][0]
        self.assertEqual((q['url'], q['status'], q['price']), (cat, 'review', 150000))
        self.assertIn('danh sách', q['note'])                               # giá lấy từ trang nhiều sản phẩm nên phải chờ xác nhận
