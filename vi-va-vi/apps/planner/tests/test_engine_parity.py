"""Đối chiếu engine Python với engine JS gốc trên 26 kịch bản (kể cả đổi món, chọn món tay).

Đáp án chuẩn do `node tools/dump_engine_fixtures.js` sinh ra từ chính src/engine.js với ngày cố định 2026-11-15.
Chạy: python manage.py test apps.planner
"""
import json
import math
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase

from apps.catalog.catalog import Catalog
from apps.planner.engine import Engine, hash01, mulberry32

FIXTURE = Path(__file__).parent / 'fixtures' / 'engine_parity.json'
REL = 1e-9


def close(a, b, path='root'):
    """So sánh đệ quy; số thực cho phép sai số tương đối 1e-9."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str) or isinstance(b, str):
        assert a == b, f'{path}: {a!r} != {b!r}'
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        assert math.isclose(a, b, rel_tol=REL, abs_tol=1e-9), f'{path}: {a!r} != {b!r}'
    elif isinstance(a, dict):
        assert isinstance(b, dict) and set(a) == set(b), f'{path}: khóa khác nhau {sorted(set(a) ^ set(b))}'
        for k in a:
            close(a[k], b[k], f'{path}.{k}')
    elif isinstance(a, (list, tuple)):
        assert isinstance(b, (list, tuple)) and len(a) == len(b), f'{path}: độ dài {len(a)} != {len(b)}'
        for i, (x, y) in enumerate(zip(a, b)):
            close(x, y, f'{path}[{i}]')
    else:
        raise AssertionError(f'{path}: kiểu lạ {type(a)}')


def finite(x):
    return x if (x is not None and math.isfinite(x)) else None


def slim_plan(p):
    if not p:
        return None
    return {'mode': p['mode'], 'seed': p['seed'],
            'days': [{'i': d['i'], 'meals': [{'slot': m['slot'], 'items': [{'d': it['d'], 's': it['s'], 'role': it['role']} for it in m['items']]}
                                             for m in d['meals']]} for d in p['days']]}


def slim_ev(e):
    if not e:
        return None
    return {
        'totals': e['totals'], 'nutAvg': e['nutAvg'], 'distinct': e['distinct'], 'byCat': e['byCat'],
        'shop': [{k: s[k] for k in ('id', 'need', 'have', 'toBuy', 'buy', 'cost', 'unit', 'leftover', 'cat')} for s in e['shop']],
        'fromFridge': [s['id'] for s in e['fromFridge']],
        'days': [{'i': d['i'], 'date': d['date'].isoformat(), 'cost': d['cost'], 'n': d['n'],
                  'meals': [{'slot': m['slot'], 'cost': m['cost'], 'n': m['n'],
                             'items': [{k: it[k] for k in ('d', 's', 'role', 'cost', 'free', 'n')} for it in m['items']]} for m in d['meals']]}
                 for d in e['days']],
    }


def slim_report(r):
    out = _slim_report(r)
    if r.get('blocked'):
        # JSON của bản JS bỏ các khóa có giá trị undefined, nên báo cáo bị từ chối không có 3 khóa này
        for k in ('planObj', 'ev', 'minEval'):
            out.pop(k, None)
    return out


def _slim_report(r):
    T = r['T']
    return {
        'blocked': r.get('blocked') or None, 'T': T, 'portions': r['portions'], 'snackPortions': r['snackPortions'],
        'fridgeItems': r.get('fridgeItems'), 'fridgeValue': r.get('fridgeValue'), 'urgentItems': r.get('urgentItems'),
        'allowedCount': r.get('allowedCount'), 'hiddenHits': r.get('hiddenHits'),
        'missing': r['missing'], 'minTotal': finite(r.get('minTotal')), 'minCash': finite(r.get('minCash')),
        'feasible': r['feasible'], 'tight': r.get('tight'), 'tol': r.get('tol'),
        'retried': r.get('retried', False), 'fallbackMin': r.get('fallbackMin', False),
        'planObj': slim_plan(r.get('planObj')), 'ev': slim_ev(r.get('ev')), 'minEval': slim_ev(r.get('minEval')),
    }


class HelperParity(SimpleTestCase):
    def test_mulberry32_matches_js(self):
        # giá trị đầu tiên của mulberry32(7932) do engine JS in ra
        self.assertAlmostEqual(mulberry32(7932)(), 0.56912403809838, places=13)

    def test_hash01_matches_js(self):
        # kiểm lại bằng công thức: các giá có jitter từ hash01 phải khớp bảng giá đã xuất
        cat = Catalog.from_seed()
        ing = cat.ing['thit_ba_roi']
        self.assertEqual(ing['upd']['a'], math.floor(hash01('thit_ba_roia' + 'u') * 4))
        self.assertEqual(ing['upd']['b'], math.floor(hash01('thit_ba_roib' + 'u') * 4))


class EngineParity(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fx = json.loads(FIXTURE.read_text(encoding='utf-8'))
        cls.engine = Engine(Catalog.from_seed())
        cls.today = date.fromisoformat(cls.fx['today'])

    def test_all_scenarios(self):
        self.assertGreaterEqual(len(self.fx['scenarios']), 20)
        for sc in self.fx['scenarios']:
            with self.subTest(scenario=f"{sc['id']}#{sc['seed']}"):
                rep = self.engine.run(sc['input'], sc['fridge'], sc['seed'], self.today)
                close(slim_report(rep), sc['report'], f"{sc['id']}#{sc['seed']}")

    def test_swap_and_set_dish(self):
        n_acts = 0
        for sc in self.fx['scenarios']:
            if not sc['actions']:
                continue
            with self.subTest(scenario=f"{sc['id']}#{sc['seed']}"):
                rep = self.engine.run(sc['input'], sc['fridge'], sc['seed'], self.today)
                ctx, plan = rep['ctx'], rep['planObj']
                for a in sc['actions']:
                    n_acts += 1
                    if a['op'] == 'swap':
                        ok = self.engine.swap(ctx, plan, a['di'], a['mi'], a['ii'])
                        self.assertEqual(ok, a['ok'])
                        self.engine.reevaluate(rep)
                        self.assertEqual(plan['days'][a['di']]['meals'][a['mi']]['items'][a['ii']].get('tried'), a['tried'])
                    else:
                        if a['dish']:
                            self.assertEqual(self.engine.set_dish(ctx, plan, a['di'], a['mi'], a['ii'], a['dish']), a['ok'])
                        if a['bad']:
                            self.assertFalse(self.engine.set_dish(ctx, plan, a['di'], a['mi'], a['ii'], a['bad']))
                        self.engine.reevaluate(rep)
                    close(slim_plan(plan), a['plan'], f"{sc['id']}#{sc['seed']}:{a['op']}")
                    close(rep['ev']['totals']['purchase'], a['purchase'], 'purchase')
        self.assertGreater(n_acts, 10)

    def test_known_golden_values(self):
        """Giá trị gốc ghi trong báo cáo của engine JS cho kịch bản mặc định, hạt giống 1."""
        sc = next(s for s in self.fx['scenarios'] if s['id'] == 'gd' and s['seed'] == 1)
        rep = self.engine.run(sc['input'], sc['fridge'], 1, self.today)
        self.assertEqual(rep['T']['kcal'], 1600)
        self.assertEqual([t['kcal'] for t in rep['T']['per']], [1260, 1940])
        self.assertAlmostEqual(rep['T']['share'][0], 0.7875, places=6)
        self.assertAlmostEqual(rep['T']['share'][1], 1.2125, places=6)
        self.assertAlmostEqual(rep['minTotal'], 109728.425, places=3)
        self.assertEqual(rep['minCash'], 123548)
