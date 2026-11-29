"""Catalog đọc từ cơ sở dữ liệu phải cho đúng cùng thực đơn với file seed (thứ tự, giá, công thức)."""
import json
from datetime import date
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from apps.catalog.catalog import Catalog, get_catalog, reset_cache
from apps.catalog.models import PriceQuote, Supplier
from apps.planner.engine import Engine
from apps.planner.tests.test_engine_parity import close, slim_report

FIXTURE = Path(__file__).parent / 'fixtures' / 'engine_parity.json'


class CatalogDbParity(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', verbosity=0)
        cls.fx = json.loads(FIXTURE.read_text(encoding='utf-8'))
        cls.today = date.fromisoformat(cls.fx['today'])

    def setUp(self):
        reset_cache()

    def test_db_catalog_matches_seed_structure(self):
        a, b = Catalog.from_seed(), Catalog.from_db()
        self.assertEqual(list(a.ing), list(b.ing))
        self.assertEqual([d['id'] for d in a.dishes], [d['id'] for d in b.dishes])
        self.assertEqual(a.cats, b.cats)
        for id in a.ing:
            self.assertEqual(a.ing[id]['prices'], b.ing[id]['prices'], id)
            self.assertEqual(list(a.ing[id]['prices']), list(b.ing[id]['prices']), id)
            self.assertEqual(a.ing[id]['n'], b.ing[id]['n'], id)
        for d in a.dishes:
            self.assertEqual(d['items'], b.dish[d['id']]['items'], d['id'])

    def test_db_catalog_gives_same_plan_as_js(self):
        engine = Engine(Catalog.from_db())
        for sc in self.fx['scenarios']:
            if sc['seed'] != 1:
                continue
            with self.subTest(sc['id']):
                rep = engine.run(sc['input'], sc['fridge'], sc['seed'], self.today)
                close(slim_report(rep), sc['report'], sc['id'])

    def test_new_ai_quote_is_used_only_when_ok_and_newest(self):
        ing = Catalog.from_db().ing['thit_ba_roi']
        old = ing['prices']['a']
        sup = Supplier.objects.get(code='a')
        q = PriceQuote.objects.create(ingredient_id=PriceQuote.objects.first().ingredient_id, supplier=sup, price=1, observed_on=date.today(), kind='ai', status='review')
        # báo giá cần xác nhận không được dùng
        self.assertEqual(get_catalog(refresh=True).ing[q.ingredient.code]['prices']['a'], Catalog.from_seed().ing[q.ingredient.code]['prices']['a'])
        q.status = 'ok'
        q.save()                      # tín hiệu post_save làm mới cache
        self.assertEqual(get_catalog().ing[q.ingredient.code]['prices']['a'], 1)
        self.assertEqual(get_catalog().ing[q.ingredient.code]['upd']['a'], 0)
        self.assertNotEqual(old, 1)
