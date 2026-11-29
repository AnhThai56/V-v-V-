"""Nhập công thức từ web: không còn khớp nhầm do bỏ dấu, rau quả phụ không làm hỏng cả món, nguyên liệu chính còn thiếu thì ghi lại cho quản trị."""
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.ai import services
from apps.ai.models import MissingIngredient
from apps.catalog.catalog import get_catalog, reset_cache
from apps.pantry.parser import Parser

CANH_CHUA = {'found': True, 'name': 'Canh chua cá', 'group': 'rau', 'steps': 'nấu', 'ingredients': [
    {'name': 'Cá rô phi', 'qty': 300, 'unit': 'g'}, {'name': 'Cà chua', 'qty': 2, 'unit': 'quả'}, {'name': 'Giá đỗ', 'qty': 100, 'unit': 'g'},
    {'name': 'Dứa', 'qty': 100, 'unit': 'g'}, {'name': 'Đậu bắp', 'qty': 80, 'unit': 'g'}, {'name': 'Nước cốt me', 'qty': 3, 'unit': 'muỗng'},
    {'name': 'Ngò gai', 'qty': 10, 'unit': 'g'}, {'name': 'Hành lá', 'qty': 10, 'unit': 'g'}]}


class AccentGuard(SimpleTestCase):
    def test_conflicting_accents_are_detected(self):
        self.assertTrue(services.accent_conflict('Đậu bắp', 'Dầu ăn'))              # đậu bắp (okra) không phải dầu ăn
        self.assertTrue(services.accent_conflict('Nước cốt me', 'Mè rang'))         # me (tamarind) không phải mè (sesame)
        self.assertFalse(services.accent_conflict('Dầu ăn', 'Dầu ăn'))
        self.assertFalse(services.accent_conflict('Thịt ba chỉ', 'Thịt ba rọi heo'))   # đồng nghĩa hợp lệ vẫn qua (có từ trùng cả dấu)
        self.assertFalse(services.accent_conflict('dau an', 'Dầu ăn'))               # chữ không dấu thì không đủ căn cứ để kết luận

    def test_minor_produce_and_blocking_missing(self):
        self.assertTrue(all(services.is_minor_produce(x) for x in ('Dứa', 'đậu bắp', 'Ngò gai', 'nước cốt me', 'me chua')))
        self.assertFalse(services.is_minor_produce('bột năng'))
        self.assertEqual(services.blocking_missing(['Dứa', 'muối', 'Bột năng', 'Đậu bắp', 'Rượu vang']), ['Bột năng', 'Rượu vang'])


class MapRecipe(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)

    def setUp(self):
        reset_cache()

    def test_canh_chua_is_accepted_without_wrong_matches(self):
        cat = get_catalog()
        items, unmapped, err = services.map_recipe(CANH_CHUA, cat, Parser(cat))
        codes = [c for c, _q in items]
        self.assertEqual(err, '')                                                    # dứa, đậu bắp, me, ngò gai chỉ là rau quả phụ: bỏ qua, không từ chối món
        self.assertNotIn('dau_an', codes)                                            # đậu bắp không bị tính thành dầu ăn
        self.assertNotIn('me', codes)                                                # me chua không bị tính thành mè (dị ứng mè)
        self.assertIn('ca_ro_phi', codes)
        self.assertEqual({'Dứa', 'Đậu bắp', 'Nước cốt me', 'Ngò gai'}, set(unmapped))

    def test_main_ingredient_missing_still_blocks_and_is_recorded(self):
        cat = get_catalog()
        data = {**CANH_CHUA, 'ingredients': CANH_CHUA['ingredients'] + [{'name': 'Bột năng', 'qty': 20, 'unit': 'g'}]}
        items, unmapped, err = services.map_recipe(data, cat, Parser(cat))
        self.assertIn('Bột năng', err)
        self.assertIn('Đã ghi lại để quản trị bổ sung', err)
        services.record_missing(services.blocking_missing(unmapped), 'canh chua cá')
        services.record_missing(services.blocking_missing(unmapped), 'canh chua tôm')
        row = MissingIngredient.objects.get(name='bột năng')
        self.assertEqual((row.hits, row.last_query), (2, 'canh chua tôm'))

    def test_admin_lists_the_most_wanted_missing_ingredients_first(self):
        MissingIngredient.objects.create(name='nấm hương', hits=1)
        MissingIngredient.objects.create(name='bột năng', hits=5)
        self.assertEqual([m.name for m in MissingIngredient.objects.all()], ['bột năng', 'nấm hương'])
