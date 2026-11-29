"""Trải nghiệm người dùng mới: lần lập đầu không bị chặn, và thực đơn đầu tiên không rơi vào "thực đơn rẻ nhất" khi ngân sách còn dư."""
from datetime import date

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalog.catalog import reset_cache
from apps.planner import inputs, services
from apps.planner.models import PlanRecord
from apps.planner.tests.test_flows import AJAX, form
from apps.planner.views import _fit_to_plan

User = get_user_model()


def husband_alone(today):
    """Ca đã gặp khi người dùng mới xóa bớt một thành viên khỏi form mặc định: 1 người, 400.000đ, 3 ngày, dị ứng hải sản."""
    inp = inputs.preset_input('gd', today)
    inp['members'] = [inp['members'][1]]
    return inputs.sync(inp)


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class FirstRun(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.free = User.objects.create_user('moi1', 'moi1@example.com', 'pw-Test-12345')
        cls.prem = User.objects.create_user('moi2', 'moi2@example.com', 'pw-Test-12345')
        cls.prem.profile.grant_premium(30)

    def setUp(self):
        reset_cache()

    # ----------------------------------------------------------- lần lập đầu không bị chặn
    def test_form_is_prefilled_within_the_free_plan_limit_and_says_why(self):
        self.client.force_login(self.free)
        r = self.client.get('/lap-thuc-don/')
        self.assertEqual(r.content.decode().count('name="members"'), 1)
        self.assertContains(r, 'Gói Miễn phí quản lý 1 thành viên')
        self.assertContains(r, 'Nhiều người hơn cần Premium')

    def test_new_free_user_builds_a_menu_from_what_the_form_sends(self):
        self.client.force_login(self.free)
        r = self.client.post('/lap-thuc-don/chay/', form(members=1), **AJAX)
        self.assertNotContains(r, 'Vượt giới hạn')
        self.assertEqual(PlanRecord.objects.filter(user=self.free).count(), 1)

    def test_premium_keeps_the_full_family_preset(self):
        self.client.force_login(self.prem)
        r = self.client.get('/lap-thuc-don/')
        self.assertEqual(r.content.decode().count('name="members"'), 2)
        self.assertNotContains(r, 'quản lý 1 thành viên')

    def test_presets_are_trimmed_for_free_too(self):
        self.client.force_login(self.free)
        r = self.client.get('/lap-thuc-don/?preset=tuchoi')                              # kịch bản 2 người, có người đang mang thai
        self.assertEqual(r.content.decode().count('name="members"'), 1)

    def test_fit_to_plan_is_a_noop_when_within_the_limit(self):
        inp = inputs.preset_input('sv', date.today())
        out, note = _fit_to_plan(inp, self.free.profile.limits)
        self.assertEqual((out['people'], note), (1, ''))

    # ----------------------------------------------------------- thực đơn đầu tiên
    def test_seed_one_falls_back_to_the_cheapest_menu_but_another_seed_does_not(self):
        today = date.today()
        inp = husband_alone(today)
        eng = services.engine()
        first = eng.run(inp, [], 1, today)
        if not first.get('fallbackMin'):
            self.skipTest('hạt giống 1 không rơi vào thực đơn rẻ nhất với dữ liệu hiện tại')
        self.assertLess(first['ev']['totals']['purchase'], services.SLACK_FOR_RETRY * inp['budget'])      # còn dư nhiều ngân sách
        rep, seed = services.pick_seed(eng, inp, [], 1, today)
        self.assertGreater(seed, 1)
        self.assertFalse(rep['fallbackMin'])
        self.assertLessEqual(rep['ev']['totals']['purchase'], inp['budget'])

    def test_infeasible_budget_does_not_waste_extra_tries(self):
        today = date.today()
        inp = inputs.preset_input('thieu', today)                                        # 150.000đ cho 2 người 5 ngày: không đủ
        calls = []
        real = services.engine()

        class Spy:
            def run(self, *a, **k):
                calls.append(a[2])
                return real.run(*a, **k)
        rep, seed = services.pick_seed(Spy(), inp, [], 1, today)
        self.assertEqual((seed, calls), (1, [1]))

    def test_menu_saved_from_the_form_keeps_the_chosen_seed_and_reseed_goes_on_from_it(self):
        self.client.force_login(self.prem)
        self.client.post('/lap-thuc-don/chay/', form(members=1), **AJAX)
        first = PlanRecord.objects.get(user=self.prem)
        self.assertFalse(first.fallback_min)
        self.client.post(reverse('planner:reseed', args=[first.pk]), {}, **AJAX)
        second = PlanRecord.objects.filter(user=self.prem).first()
        self.assertNotEqual(second.pk, first.pk)
        self.assertGreater(second.seed, first.seed)
