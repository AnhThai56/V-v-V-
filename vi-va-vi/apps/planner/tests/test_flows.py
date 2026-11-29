"""Kiểm thử luồng đầu cuối bằng Django test client: gói Free/Premium, từ chối an toàn, đổi món, tủ lạnh, đặt mua nhanh, bếp ăn, AI (chế độ mẫu)."""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.ai import safety, services as ai_services
from apps.catalog.catalog import Catalog, reset_cache
from apps.catalog.models import Dish, PriceQuote
from apps.kitchens.models import Kitchen, KitchenMember
from apps.pantry.models import PantryItem
from apps.pantry.parser import Parser
from apps.planner.models import PlanRecord
from apps.shopping.models import CartHandoff

User = get_user_model()
AJAX = {'HTTP_X_REQUESTED_WITH': 'fetch'}


def form(members=1, days=3, budget=400000, **over):
    d = {'budget': str(budget), 'days': str(days), 'meals': '3', 'start': (date.today() + timedelta(days=1)).isoformat(), 'region': 'hcm',
         'allergies': ['haisan'], 'style': 'man', 'tolerance': '10000', 'useMarket': 'on', 'members': [str(i) for i in range(members)]}
    for i in range(members):
        d.update({f'm{i}_name': f'Người {i + 1}', f'm{i}_sex': 'nu' if i % 2 == 0 else 'nam', f'm{i}_age': '30', f'm{i}_height': '160',
                  f'm{i}_weight': '58', f'm{i}_activity': 'nhe', f'm{i}_goal': 'normal'})
    d.update(over)
    return d


@override_settings(AI_SYNC_JOBS=True, DEEPSEEK_API_KEY='', AI_PROVIDER='deepseek', DEMO_MODE=True)
class Flows(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.free = User.objects.create_user('free1', 'f@example.com', 'pw-Test-12345')
        cls.prem = User.objects.create_user('prem1', 'p@example.com', 'pw-Test-12345')
        cls.prem.profile.grant_premium(30)

    def setUp(self):
        reset_cache()

    # ----------------------------------------------------------- trang công khai
    def test_public_pages(self):
        for url in ('/', '/bang-gia/', '/du-lieu/', '/dang-nhap/', '/dang-ky/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for tab in ('gia', 'mon', 'di-ung', 'han-dung', 'anh'):
            self.assertEqual(self.client.get('/du-lieu/', {'tab': tab}).status_code, 200, tab)
        self.assertContains(self.client.get('/'), 'Ăn đủ chất')

    def test_private_pages_require_login(self):
        for url in ('/lap-thuc-don/', '/tu-lanh/', '/di-cho/', '/bep-an/', '/cong-dong/', '/tro-ly-ai/', '/thi-truong/'):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn('/dang-nhap/', r['Location'])

    def test_signup_creates_free_profile_and_demo_login(self):
        r = self.client.post('/dang-ky/', {'username': 'newbie', 'email': 'n@example.com', 'password1': 'Matkhau-Rat-Dai-91', 'password2': 'Matkhau-Rat-Dai-91'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(User.objects.get(username='newbie').profile.tier_key, 'free')
        call_command('seed_demo', verbosity=0)
        self.client.logout()
        self.assertEqual(self.client.post('/dung-thu/premium/').status_code, 302)
        self.assertEqual(self.client.get('/lap-thuc-don/').status_code, 200)
        self.assertTrue(User.objects.get(username='demo_premium').profile.is_premium)

    # ----------------------------------------------------------- lập thực đơn và gói
    def test_free_limits_members_and_days(self):
        self.client.force_login(self.free)
        r = self.client.post('/lap-thuc-don/chay/', form(members=2), **AJAX)
        self.assertContains(r, 'Vượt giới hạn của gói Miễn phí')
        r = self.client.post('/lap-thuc-don/chay/', form(members=1, days=5), **AJAX)
        self.assertContains(r, 'tối đa 3 ngày')
        self.assertEqual(PlanRecord.objects.filter(user=self.free).count(), 0)

    def test_free_plan_and_quota(self):
        self.client.force_login(self.free)
        r = self.client.post('/lap-thuc-don/chay/', form(), **AJAX)
        html = r.content.decode()
        self.assertTrue('Trong ngân sách' in html or 'Sát ngân sách' in html)         # thực đơn tốt dùng gần hết ngân sách nên nhãn có thể là "Sát ngân sách"
        self.assertNotIn('Vượt nhẹ ngân sách', html)
        rec = PlanRecord.objects.get(user=self.free)
        self.assertEqual(rec.status, 'ok')
        self.assertLessEqual(rec.purchase, 400000 + 10000)
        for _ in range(4):
            self.client.post('/lap-thuc-don/chay/', form(), **AJAX)
        r = self.client.post('/lap-thuc-don/chay/', form(), **AJAX)       # lượt thứ 6 của gói 5 lượt/tháng
        self.assertContains(r, 'đã dùng hết 5 lượt')

    def test_premium_family_plan_and_tabs(self):
        self.client.force_login(self.prem)
        r = self.client.post('/lap-thuc-don/chay/', form(members=2, days=5), **AJAX)
        self.assertContains(r, 'Tối ưu mua nhiều cửa hàng')
        self.assertContains(r, 'Nên mua ở đâu')
        self.assertEqual(self.client.get(f'/lap-thuc-don/{PlanRecord.objects.get(user=self.prem).pk}/').status_code, 200)

    def test_refusal_rules(self):
        self.client.force_login(self.prem)
        r = self.client.post('/lap-thuc-don/chay/', form(members=1, **{'m0_preg': 'on'}), **AJAX)
        self.assertContains(r, 'không lập thực đơn')
        self.assertContains(r, 'bác sĩ')
        r = self.client.post('/lap-thuc-don/chay/', form(members=1, **{'m0_age': '17'}), **AJAX)
        self.assertContains(r, 'ngoài độ tuổi 18')
        r = self.client.post('/lap-thuc-don/chay/', form(members=1, **{'m0_chronic': 'on'}), **AJAX)
        self.assertContains(r, 'bệnh mạn tính')
        self.assertEqual(PlanRecord.objects.filter(user=self.prem, status='blocked').count(), 3)

    def test_insufficient_data_message(self):
        self.client.force_login(self.prem)
        r = self.client.post('/lap-thuc-don/chay/', form(members=1, allergies=['dau_nanh', 'dau_phong', 'me', 'gluten'], style='thuanchay'), **AJAX)
        self.assertContains(r, 'Dữ liệu hiện chưa đủ')

    def test_swap_and_pick_respect_allergy(self):
        self.client.force_login(self.prem)
        self.client.post('/lap-thuc-don/chay/', form(members=1, days=2), **AJAX)
        rec = PlanRecord.objects.get(user=self.prem)
        before = str(rec.plan['days'])
        self.assertEqual(self.client.post(f'/lap-thuc-don/{rec.pk}/doi-mon/', {'di': 0, 'mi': 1, 'ii': 1}).status_code, 200)
        rec.refresh_from_db()
        self.assertNotEqual(before, str(rec.plan['days']))
        picker = self.client.get(f'/lap-thuc-don/{rec.pk}/chon-mon/', {'di': 0, 'mi': 1, 'ii': 1})
        self.assertEqual(picker.status_code, 200)
        self.assertNotContains(picker, 'Tôm rim')          # dị ứng hải sản: không được xuất hiện trong danh sách chọn
        item = rec.plan['days'][0]['meals'][1]['items'][1]
        self.client.post(f'/lap-thuc-don/{rec.pk}/chon-mon/', {'di': 0, 'mi': 1, 'ii': 1, 'dish': 'tom_rim'})
        rec.refresh_from_db()
        self.assertEqual(rec.plan['days'][0]['meals'][1]['items'][1]['d'], item['d'])     # món chứa tôm bị từ chối, giữ nguyên
        self.client.post(f'/lap-thuc-don/{rec.pk}/chon-mon/', {'di': 0, 'mi': 1, 'ii': 1, 'dish': 'ga_kho_gung'})
        rec.refresh_from_db()
        self.assertEqual(rec.plan['days'][0]['meals'][1]['items'][1]['d'], 'ga_kho_gung')

    # ----------------------------------------------------------- tủ lạnh
    def test_pantry_parser_and_quick_add(self):
        p = Parser(Catalog.from_seed())
        r = p.parse('6 quả trứng, 300g thịt ba rọi, 1 bó rau muống, nửa ký cà chua, dưa cải')
        got = {i['id']: i['q'] for i in r['items']}
        self.assertEqual(got['trung_ga'], 6)
        self.assertEqual(got['thit_ba_roi'], 300)
        self.assertEqual(got['rau_muong'], 300)
        self.assertEqual(got['ca_chua'], 500)
        self.assertEqual(r['unknown'], ['dưa cải'])
        self.client.force_login(self.free)
        res = self.client.post('/tu-lanh/nhanh/', {'text': '6 quả trứng, 300g thịt ba rọi'})
        self.assertContains(res, 'Đã thêm')
        self.assertEqual(PantryItem.objects.get(user=self.free, ingredient__code='trung_ga').qty, 6)

    def test_pantry_limit_for_free(self):
        self.client.force_login(self.free)
        from apps.catalog.models import Ingredient
        for ing in Ingredient.objects.all()[:25]:
            PantryItem.objects.create(user=self.free, ingredient=ing, qty=1, added=date.today(), loc='kho')
        r = self.client.post('/tu-lanh/nhanh/', {'text': 'một ký gạo lứt, 2 chai nước tương'})
        self.assertEqual(self.free.pantry.count(), 25)
        self.assertContains(r, 'tối đa 25')

    # ----------------------------------------------------------- đặt mua nhanh
    def _plan(self, user, **kw):
        self.client.force_login(user)
        self.client.post('/lap-thuc-don/chay/', form(**kw), **AJAX)
        return PlanRecord.objects.filter(user=user).first()

    def test_quick_order_single_and_commission_and_pantry(self):
        rec = self._plan(self.free)
        r = self.client.post(f'/di-cho/dat-mua/{rec.pk}/', {'mode': 'single'})
        self.assertEqual(r.status_code, 302)
        h = CartHandoff.objects.get(user=self.free)
        self.assertEqual(h.status, 'created')
        self.assertTrue(h.supplier.online)
        self.assertEqual(h.est_commission, int(round(float(h.commission_rate) * h.subtotal)))
        self.assertGreater(h.subtotal, 0)
        # giỏ là nơi online rẻ nhất, không bị hoa hồng chi phối
        rows = {r['id']: r for r in __import__('apps.planner.viewmodel', fromlist=['x']).build(rec, __import__('apps.planner.services', fromlist=['x']).report_for(rec), Catalog.from_db(), {}, False)['prov']['rows']}
        self.assertEqual(h.supplier.code, min((r for r in rows.values() if r['online']), key=lambda r: r['total'])['id'])
        self.assertEqual(self.client.get(f'/di-cho/gio/{h.ref_code}/').status_code, 200)
        self.client.post(f'/di-cho/gio/{h.ref_code}/thao-tac/', {'action': 'confirm'})
        h.refresh_from_db()
        self.assertEqual(h.status, 'confirmed')
        self.assertTrue(self.free.pantry.filter(added=date.today()).exists())

    def test_split_order_is_premium_only(self):
        rec = self._plan(self.free)
        r = self.client.post(f'/di-cho/dat-mua/{rec.pk}/', {'mode': 'split'})
        self.assertIn('/nang-cap/', r['Location'])
        self.assertEqual(CartHandoff.objects.filter(user=self.free).count(), 0)
        rec2 = self._plan(self.prem, members=2, days=5)
        self.client.post(f'/di-cho/dat-mua/{rec2.pk}/', {'mode': 'split'})
        hs = CartHandoff.objects.filter(user=self.prem)
        self.assertGreaterEqual(hs.count(), 1)
        self.assertEqual(len({h.split_group for h in hs}), 1)

    def test_split_never_worse_than_single(self):
        from apps.planner import services, viewmodel
        rec = self._plan(self.prem, members=2, days=5)
        vm = viewmodel.build(rec, services.report_for(rec), Catalog.from_db(), {}, True)
        self.assertLessEqual(vm['split']['total'], vm['prov']['single']['total'] + 1e-6)
        self.assertGreaterEqual(vm['split']['saving'], -1e-6)

    def test_analytics_and_commission_gates(self):
        self.client.force_login(self.free)
        self.assertContains(self.client.get('/chi-tieu/'), 'dành cho Premium')
        self.assertEqual(self.client.get('/van-hanh/hoa-hong/').status_code, 302)       # chỉ nhân viên
        self.client.force_login(self.prem)
        self._plan(self.prem)
        self.assertContains(self.client.get('/chi-tieu/'), 'Tiền đi chợ')

    # ----------------------------------------------------------- bếp ăn
    def test_kitchen_plan_and_csv(self):
        u = User.objects.create_user('bep1', 'b@example.com', 'pw-Test-12345')
        self.client.force_login(u)
        r = self.client.post('/bep-an/tao/', {'name': 'Bếp thử', 'kind': 'industrial', 'portions': '300', 'meals_per_day': '1', 'days': '5',
                                              'budget_per_portion': '28000', 'kcal_per_portion': '750', 'allergies': ['haisan']})
        k = Kitchen.objects.get(owner=u)
        self.assertRedirects(r, f'/bep-an/{k.pk}/')
        self.client.post(f'/bep-an/{k.pk}/lap-thuc-don/')
        page = self.client.get(f'/bep-an/{k.pk}/')
        self.assertContains(page, 'Đơn nhập hàng gộp')
        plan = k.plans.first()
        self.assertEqual(plan.status, 'ok')
        self.assertLessEqual(plan.cost_per_portion, 28000 * 1.02)
        csv = self.client.get(f'/bep-an/{k.pk}/don-nhap/{plan.pk}.csv')
        self.assertEqual(csv.status_code, 200)
        self.assertIn('Nhà cung cấp', csv.content.decode('utf-8-sig'))
        k.subscribed_until = date.today() - timedelta(days=1)
        k.save()
        self.client.post(f'/bep-an/{k.pk}/lap-thuc-don/')
        self.assertEqual(k.plans.count(), 1)             # hết hạn gói: không lập thêm
        other = User.objects.create_user('bep2', 'b2@example.com', 'pw-Test-12345')
        self.client.force_login(other)
        self.assertEqual(self.client.get(f'/bep-an/{k.pk}/').status_code, 404)

    # ----------------------------------------------------------- AI (chế độ mẫu)
    def test_ai_price_job_mock_and_apply(self):
        self.client.force_login(self.prem)
        r = self.client.post('/tro-ly-ai/tim-gia/', {'sup': ['a', 'b'], 'ing': ['thit_ba_roi', 'trung_ga']}, **AJAX)
        self.assertContains(r, 'Dữ liệu mẫu')
        job = self.prem.ai_jobs.first()
        self.assertEqual(job.status, 'done')
        self.assertEqual(len(job.result['quotes']), 4)
        self.assertTrue(all(q['mock'] for q in job.result['quotes']))
        n0 = PriceQuote.objects.count()
        self.client.post(f'/tro-ly-ai/viec/{job.pk}/ap-dung/')
        self.assertEqual(PriceQuote.objects.count(), n0 + 4)
        self.assertFalse(PriceQuote.objects.filter(kind='ai').exists())          # chế độ mẫu không giả làm "AI thật"

    def test_ai_quota_free(self):
        self.client.force_login(self.free)
        for _ in range(3):
            self.client.post('/tro-ly-ai/tim-gia/', {'sup': ['a'], 'ing': ['gao']}, **AJAX)
        r = self.client.post('/tro-ly-ai/tim-gia/', {'sup': ['a'], 'ing': ['gao']}, **AJAX)
        self.assertContains(r, 'đã dùng hết 3 lượt')

    def test_ai_chat_safety_and_local_answers(self):
        self.client.force_login(self.prem)
        r = self.client.post('/tro-ly-ai/hoi/', {'text': 'Mình đang mang thai, nên ăn gì để giảm cân?'})
        self.assertContains(r, 'bác sĩ')
        self.assertTrue(self.prem.ai_turns.filter(refused=True).exists())
        r = self.client.post('/tro-ly-ai/hoi/', {'text': 'Rau muống bảo quản được bao lâu?'})
        self.assertContains(r, 'Ngăn mát 3 ngày')          # rau ăn lá: bảng hạn dùng của hệ thống
        r = self.client.post('/tro-ly-ai/hoi/', {'text': 'Giá thịt ba rọi ở đâu rẻ?'})
        self.assertContains(r, 'rẻ nhất ở')

    def test_ai_explain_uses_only_engine_numbers(self):
        rec = self._plan(self.prem, members=2, days=3)
        r = self.client.get(f'/tro-ly-ai/giai-thich/{rec.pk}/')
        self.assertContains(r, 'Tiền đi chợ')
        self.assertContains(r, 'Sinh từ luật')

    def test_recipe_import_mock_goes_pending_and_not_used_until_approved(self):
        self.client.force_login(self.prem)
        r = self.client.post('/tro-ly-ai/tim-cong-thuc/', {'query': 'canh chua cá'}, **AJAX)
        self.assertContains(r, 'Lưu vào món chờ duyệt')
        job = self.prem.ai_jobs.first()
        self.client.post(f'/tro-ly-ai/viec/{job.pk}/luu-mon/', {'idx': 0})
        d = Dish.objects.get(status='pending')
        self.assertNotIn(d.code, Catalog.from_db().dish)
        self.client.post(f'/tro-ly-ai/duyet-mon/{d.pk}/', {'act': 'approve'})
        self.assertIn(d.code, Catalog.from_db().dish)

    # ----------------------------------------------------------- cộng đồng
    def test_community_post_and_chat(self):
        self.client.force_login(self.free)
        self.client.post('/cong-dong/dang/', {'type': 'pass', 'text': 'Dư 6 quả trứng, pass 15k'})
        self.assertContains(self.client.get('/cong-dong/'), 'Dư 6 quả trứng')
        r = self.client.post('/cong-dong/tro-chuyen/', {'text': 'Mình lấy trứng nhé'})
        self.assertContains(r, 'Mình lấy trứng nhé')


class Safety(TestCase):
    def test_triage(self):
        self.assertIn('pregnancy', safety.triage('Em có bầu 5 tháng'))
        self.assertIn('chronic', safety.triage('Bố tôi bị đái tháo đường'))
        self.assertIn('breastfeeding', safety.triage('đang cho con bú'))
        self.assertIn('severe_allergy', safety.triage('Con từng bị sốc phản vệ'))
        self.assertEqual(safety.triage('Cách luộc rau muống xanh'), [])

    def test_price_conversion_and_number_check(self):
        cat = Catalog.from_seed()
        # 145.000đ/kg thịt ba rọi (đơn vị gốc g, pricePer 1000) => 145000 mỗi 1000 g
        self.assertAlmostEqual(ai_services.price_per_pack(cat.ing['thit_ba_roi'], 145000, 1, 'kg'), 145000)
        self.assertAlmostEqual(ai_services.price_per_pack(cat.ing['thit_ba_roi'], 72500, 500, 'g'), 145000)
        # trứng gà tính theo quả: 3.300đ/quả, pricePer 1 => 3.300
        self.assertAlmostEqual(ai_services.price_per_pack(cat.ing['trung_ga'], 33000, 10, 'quả'), 3300)
        self.assertIsNone(ai_services.price_per_pack(cat.ing['thit_ba_roi'], 100, 1, 'thùng'))
        self.assertTrue(ai_services.price_in_text(145000, 'Thịt ba rọi 145.000đ/kg'))
        self.assertFalse(ai_services.price_in_text(99000, 'Thịt ba rọi 145.000đ/kg'))
