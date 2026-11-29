"""AI tự chạy sau khi lập thực đơn: người dùng nhập ở thanh bên, thuật toán lập thực đơn, rồi AI tự tìm giá và chọn sản phẩm rẻ nhất ở các nơi bán đã chọn.

Chế độ mẫu (không khóa AI) và việc nền chạy ngay trong yêu cầu (AI_SYNC_JOBS) nên không gọi mạng thật.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts import usage
from apps.ai.models import AIJob
from apps.catalog.catalog import reset_cache
from apps.planner import services
from apps.planner.models import PlanRecord
from apps.planner.tests.test_flows import AJAX, form

User = get_user_model()


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class AutoAiAfterPlan(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.free = User.objects.create_user('free3', 'f3@example.com', 'pw-Test-12345')
        cls.prem = User.objects.create_user('prem3', 'p3@example.com', 'pw-Test-12345')
        cls.prem.profile.grant_premium(30)

    def setUp(self):
        reset_cache()

    def run_plan(self, user, form_kw=None, **extra):
        self.client.force_login(user)
        return self.client.post('/lap-thuc-don/chay/', {**form(**(form_kw or {})), **extra}, **AJAX)

    def test_sidebar_offers_auto_compare_with_store_choices(self):
        self.client.force_login(self.free)
        r = self.client.get('/lap-thuc-don/')
        self.assertContains(r, 'AI tự so giá sau khi lập thực đơn')
        self.assertContains(r, 'name="ai_auto" checked')                               # mặc định bật
        for name in ('Bách Hóa Xanh', 'Co.opmart', 'WinMart'):
            self.assertContains(r, name)
        self.assertContains(r, 'tối đa 5 món và 2 nơi bán')
        self.assertContains(r, 'Chưa có khóa AI nên là dữ liệu mẫu')

    def test_ai_runs_by_itself_right_after_the_menu(self):
        r = self.run_plan(self.free, ai_auto='on', ai_sup=['a', 'b'], ai_n='5')
        rec = PlanRecord.objects.get(user=self.free)
        job = AIJob.objects.get(user=self.free, kind='price_compare')
        self.assertEqual((job.params['plan'], job.params['suppliers']), (rec.pk, ['a', 'b']))
        self.assertLessEqual(len(job.params['items']), 5)
        self.assertContains(r, 'AI đang tự tìm giá')                                    # thông báo ở đầu kết quả
        self.assertContains(r, 'Giỏ rẻ nhất AI tìm được')                               # chạy đồng bộ trong test nên đã có kết quả ở tab Đi chợ
        self.assertEqual(usage.quota(self.free, 'ai_lookup').left, usage.quota(self.free, 'ai_lookup').limit - 1)   # tính đúng 1 lượt

    def test_untick_means_no_ai_and_no_lookup_used(self):
        r = self.run_plan(self.free)
        self.assertFalse(AIJob.objects.filter(kind='price_compare').exists())
        self.assertNotContains(r, 'AI đang tự tìm giá')
        self.assertEqual(usage.quota(self.free, 'ai_lookup').left, usage.quota(self.free, 'ai_lookup').limit)

    def test_the_menu_itself_is_identical_with_or_without_ai(self):
        self.run_plan(self.free)
        plain = PlanRecord.objects.filter(user=self.free).first()
        self.run_plan(self.free, ai_auto='on', ai_sup=['a', 'b'], ai_n='5')
        with_ai = PlanRecord.objects.filter(user=self.free).first()
        self.assertNotEqual(plain.pk, with_ai.pk)
        a, b = services.report_for(plain)['ev'], services.report_for(with_ai)['ev']
        self.assertEqual([(x['id'], x['buy'], x['cost']) for x in a['shop']], [(x['id'], x['buy'], x['cost']) for x in b['shop']])   # AI không đổi món, lượng, tiền

    def test_free_caps_apply_to_the_automatic_run_too(self):
        self.run_plan(self.free, ai_auto='on', ai_sup=['a', 'b', 'c'], ai_n='10')
        job = AIJob.objects.get(user=self.free, kind='price_compare')
        self.assertEqual(job.params['suppliers'], ['a', 'b'])
        self.assertLessEqual(len(job.params['items']), 5)
        self.run_plan(self.prem, ai_auto='on', ai_sup=['a', 'b', 'c'], ai_n='10')
        jp = AIJob.objects.get(user=self.prem, kind='price_compare')
        self.assertEqual(jp.params['suppliers'], ['a', 'b', 'c'])
        self.assertGreater(len(jp.params['items']), 5)

    def test_no_lookups_left_explains_why_and_the_menu_still_appears(self):
        for _ in range(usage.quota(self.free, 'ai_lookup').limit):
            usage.record(self.free, 'ai_lookup')
        r = self.run_plan(self.free, ai_auto='on', ai_sup=['a'])
        self.assertFalse(AIJob.objects.filter(kind='price_compare').exists())
        self.assertContains(r, 'AI chưa tự so giá được')
        self.assertContains(r, 'Thực đơn 3 ngày')                                       # thực đơn vẫn lập bình thường

    def test_no_store_ticked_explains_instead_of_spending_a_lookup(self):
        r = self.run_plan(self.free, ai_auto='on')
        self.assertContains(r, 'Chọn ít nhất một nơi bán')
        self.assertEqual(usage.quota(self.free, 'ai_lookup').left, usage.quota(self.free, 'ai_lookup').limit)

    def test_nothing_to_compare_when_the_menu_cannot_be_built(self):
        r = self.run_plan(self.free, {'budget': 10000}, ai_auto='on', ai_sup=['a', 'b'])
        self.assertContains(r, 'Ngân sách chưa đủ')
        self.assertFalse(AIJob.objects.filter(kind='price_compare').exists())
        self.assertNotContains(r, 'AI đang tự tìm giá')

    def test_refused_plan_never_reaches_the_ai(self):
        r = self.run_plan(self.free, {'members': 1}, ai_auto='on', ai_sup=['a'], m0_age='15')                 # dưới 18 tuổi: hệ thống từ chối
        self.assertFalse(AIJob.objects.filter(kind='price_compare').exists())
        self.assertNotContains(r, 'AI đang tự tìm giá')

    def test_result_survives_reload_and_stays_private(self):
        self.run_plan(self.free, ai_auto='on', ai_sup=['a', 'b'], ai_n='3')
        self.assertContains(self.client.get('/lap-thuc-don/'), 'Giỏ rẻ nhất AI tìm được')                    # tải lại trang vẫn còn kết quả
        self.run_plan(self.prem)                                                                             # người khác lập thực đơn không kèm AI
        self.assertNotContains(self.client.get('/lap-thuc-don/'), 'Giỏ rẻ nhất AI tìm được')

    def test_a_job_lost_in_a_restart_does_not_spin_forever(self):
        self.run_plan(self.free)
        rec = PlanRecord.objects.get(user=self.free)
        job = AIJob.objects.create(user=self.free, kind='price_compare', status='running', params={'plan': rec.pk})
        AIJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(minutes=45))
        r = self.client.get('/lap-thuc-don/')
        job.refresh_from_db()
        self.assertEqual(job.status, 'error')
        self.assertContains(r, 'Bị gián đoạn')
        self.assertNotContains(r, 'data-poll')
