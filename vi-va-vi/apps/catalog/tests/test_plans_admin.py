"""Gói, giá gói, hạn mức và quy tắc kinh doanh lưu trong cơ sở dữ liệu: sửa ở trang quản trị có hiệu lực ngay."""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.accounts import tiers
from apps.accounts.models import BusinessSettings, KitchenTier, MockPayment, PlanConfig
from apps.catalog.catalog import reset_cache
from apps.kitchens.models import Kitchen
from apps.planner.tests.test_flows import AJAX, form
from apps.shopping import optimizer

User = get_user_model()


def plan_post(key='free', **over):
    d = {'act': 'plan', 'key': key}
    cfg = PlanConfig.objects.get(key=key)
    for f in PlanConfig.FIELDS:
        v = getattr(cfg, f)
        if isinstance(v, bool):
            if v:
                d[f] = 'on'
        else:
            d[f] = str(v)
    for k, v in over.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = str(v)
    return d


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', DEMO_MODE=True)
class PlansAdmin(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.staff = User.objects.create_user('nv2', 'nv2@example.com', 'pw-Test-12345', is_staff=True)
        cls.free = User.objects.create_user('kh2', 'kh2@example.com', 'pw-Test-12345')

    def setUp(self):
        reset_cache()
        tiers.clear_cache()

    def test_defaults_come_from_migration(self):
        self.assertEqual(PlanConfig.objects.count(), 2)
        self.assertEqual([k.key for k in KitchenTier.objects.all()], ['S', 'M', 'L'])
        self.assertEqual(BusinessSettings.objects.count(), 1)
        self.assertEqual((tiers.TIERS['free']['max_members'], tiers.TIERS['premium']['max_days']), (1, 7))
        self.assertEqual(tiers.premium_price(), 49000)

    def test_only_staff_can_open_or_save(self):
        self.assertEqual(self.client.get('/quan-ly-gia/goi/').status_code, 302)
        self.client.force_login(self.free)
        self.assertEqual(self.client.get('/quan-ly-gia/goi/').status_code, 302)
        self.client.post('/quan-ly-gia/goi/', plan_post('free', max_members=9))
        self.assertEqual(PlanConfig.objects.get(key='free').max_members, 1)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get('/quan-ly-gia/goi/').status_code, 200)

    def test_editing_a_limit_takes_effect_immediately(self):
        self.client.force_login(self.free)
        self.assertContains(self.client.post('/lap-thuc-don/chay/', form(members=2), **AJAX), 'Vượt giới hạn của gói Miễn phí')
        self.client.force_login(self.staff)
        self.client.post('/quan-ly-gia/goi/', plan_post('free', max_members=2, max_days=5))
        self.assertEqual(tiers.TIERS['free']['max_members'], 2)
        self.client.force_login(self.free)
        r = self.client.post('/lap-thuc-don/chay/', form(members=2, days=5), **AJAX)
        self.assertNotContains(r, 'Vượt giới hạn')
        self.assertContains(r, 'Thực đơn 5 ngày cho 2 người')

    def test_flags_and_clamps(self):
        self.client.force_login(self.staff)
        self.client.post('/quan-ly-gia/goi/', plan_post('free', max_days=99, max_members=0, plans_per_month='abc', multi_store='on', label='  Cơ bản  '))
        c = PlanConfig.objects.get(key='free')
        self.assertEqual((c.max_days, c.max_members, c.plans_per_month, c.multi_store, c.label), (14, 1, 5, True, 'Cơ bản'))   # chặn vượt khoảng, giữ giá trị cũ khi nhập sai
        self.client.post('/quan-ly-gia/goi/', plan_post('premium', multi_store=None))
        self.assertFalse(PlanConfig.objects.get(key='premium').multi_store)

    def test_premium_price_and_days_flow_to_pages_and_payment(self):
        self.client.force_login(self.staff)
        self.client.post('/quan-ly-gia/goi/', plan_post('premium', price_vnd=59000))
        self.client.post('/quan-ly-gia/goi/', {'act': 'business', 'free_ship_from': '300000', 'ship_fee': '15000', 'premium_days': '10', 'kitchen_trial_days': '14', 'kitchen_days': '30'})
        self.client.logout()
        self.assertContains(self.client.get('/bang-gia/'), '59.000đ')
        self.client.force_login(self.free)
        self.assertContains(self.client.get('/nang-cap/'), '59.000đ')
        self.client.post('/nang-cap/')
        self.assertEqual(MockPayment.objects.get(user=self.free).amount_vnd, 59000)
        self.assertEqual(User.objects.get(pk=self.free.pk).profile.premium_until, date.today() + timedelta(days=10))

    def test_kitchen_tiers_validation_and_use(self):
        self.client.force_login(self.staff)
        bad = {'act': 'kitchen', 'max_S': '200', 'price_S': '1', 'max_M': '300', 'price_M': '2', 'max_L': '400', 'price_L': '3'}     # gói cuối không phải 500
        self.client.post('/quan-ly-gia/goi/', bad)
        self.assertEqual(KitchenTier.objects.get(key='S').max_portions, 150)
        ok = {'act': 'kitchen', 'max_S': '200', 'price_S': '1000000', 'max_M': '350', 'price_M': '2500000', 'max_L': '500', 'price_L': '5000000'}
        self.client.post('/quan-ly-gia/goi/', ok)
        self.assertEqual([(t['key'], t['max_portions'], t['price_vnd']) for t in tiers.kitchen_tiers()], [('S', 200, 1000000), ('M', 350, 2500000), ('L', 500, 5000000)])
        self.assertEqual(tiers.kitchen_tier_for(201)['key'], 'M')
        self.assertContains(self.client.get('/bang-gia/'), '1.000.000đ')
        k = Kitchen.objects.create(name='B', owner=self.staff, portions=180)
        self.assertEqual(k.tier, 'S')                      # 180 suất giờ thuộc gói S (đến 200)

    def test_shipping_rules_change_comparison(self):
        self.client.force_login(self.staff)
        self.client.post('/quan-ly-gia/goi/', {'act': 'business', 'free_ship_from': '100000', 'ship_fee': '5000', 'premium_days': '30', 'kitchen_trial_days': '7', 'kitchen_days': '30'})
        self.assertEqual(optimizer.ship_rules(), (100000, 5000))
        r = self.client.post('/lap-thuc-don/chay/', form(), **AJAX)
        self.assertContains(r, 'Miễn phí giao từ 100.000đ')
        self.assertContains(r, 'tính 5.000đ')
        self.assertContains(self.client.get('/bep-an/'), 'dùng thử 7 ngày')
