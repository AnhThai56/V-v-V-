"""Lớp dịch vụ nối engine với cơ sở dữ liệu: lập, lưu, dựng lại, đổi món."""
import copy
from datetime import date

from django.db import transaction

from apps.catalog.catalog import get_catalog

from .engine import Engine
from .models import PlanRecord

_engine = {'cat': None, 'engine': None}


def engine():
    cat = get_catalog()
    if _engine['cat'] is not cat:
        _engine['cat'], _engine['engine'] = cat, Engine(cat)
    return _engine['engine']


def fridge_of(user):
    return [it.as_engine() for it in user.pantry.select_related('ingredient')]


def _status(rep):
    if rep.get('blocked'):
        return 'blocked'
    if rep['missing']:
        return 'missing'
    if not rep['feasible']:
        return 'infeasible'
    return 'ok'


def _fill(record, rep):
    record.status = _status(rep)
    record.plan = rep.get('planObj')
    record.fallback_min = bool(rep.get('fallbackMin'))
    if rep.get('ev'):
        record.purchase = rep['ev']['totals']['purchase']
        record.consumption = rep['ev']['totals']['consumption']
    else:
        record.purchase = record.consumption = None


SEED_TRIES = 8            # số hạt giống tối đa thử khi phương án đầu rơi vào thực đơn rẻ nhất dù ngân sách còn dư nhiều
SLACK_FOR_RETRY = 0.85    # chỉ thử thêm khi thực đơn rẻ nhất chỉ tiêu dưới mức này của ngân sách
COMFORT = 0.92            # dưới mức này của ngân sách thì nhãn là "Trong ngân sách" (viewmodel.status_of), trên đó là "Sát ngân sách"


def pick_seed(eng, inp, fridge, seed, today):
    """Thuật toán dùng "thực đơn rẻ nhất" (hay lặp món, thiếu đạm) khi phương án thường vượt ngân sách. Nếu ngân sách còn dư nhiều (nghĩa là
    chỉ phương án thường của hạt giống này vượt, hạt giống khác có thể vừa) thì thử các hạt giống kế tiếp và lấy phương án đầu tiên không phải
    thực đơn rẻ nhất. Không đổi thuật toán, chỉ chọn hạt giống. Trả (báo cáo, hạt giống đã chọn)."""
    rep = eng.run(inp, fridge, seed, today)
    if not rep.get('fallbackMin') or not rep.get('ev') or rep['ev']['totals']['purchase'] >= SLACK_FOR_RETRY * inp['budget']:
        return rep, seed
    near = None                                                         # phương án vừa ngân sách nhưng sát (nhãn "Sát ngân sách"): chỉ dùng nếu không có cái thoải mái hơn
    for s in range(seed + 1, seed + SEED_TRIES):
        r2 = eng.run(inp, fridge, s, today)
        if not r2.get('ev') or r2.get('fallbackMin') or r2['ev']['totals']['purchase'] > inp['budget']:
            continue
        if r2['ev']['totals']['purchase'] < COMFORT * inp['budget']:
            return r2, s
        near = near or (r2, s)
    return near or (rep, seed)


@transaction.atomic
def run_and_save(user, inp, seed=1, title='', fridge=None, today=None):
    today = today or date.today()
    fridge = fridge_of(user) if fridge is None else fridge
    rep, seed = pick_seed(engine(), inp, fridge, seed, today)
    record = PlanRecord(user=user, title=title, input=inp, fridge=fridge, today=today, seed=seed, budget=inp['budget'],
                        people=inp['people'], days=inp['days'])
    _fill(record, rep)
    record.save()
    return record, rep


def report_for(record):
    """Dựng lại báo cáo của một thực đơn đã lưu (đúng thực đơn đang hiển thị, kể cả các lần đổi món)."""
    return engine().run(record.input, record.fridge, record.seed, record.today, saved=copy.deepcopy(record.plan) if record.plan else None)


def _locate(rep, di, mi, ii):
    try:
        return rep['planObj']['days'][di]['meals'][mi]['items'][ii]
    except (TypeError, IndexError, KeyError):
        return None


@transaction.atomic
def swap(record, di, mi, ii):
    rep = report_for(record)
    if not rep.get('planObj') or _locate(rep, di, mi, ii) is None:
        return False
    ok = engine().swap(rep['ctx'], rep['planObj'], di, mi, ii)
    if ok:
        engine().reevaluate(rep)
        _fill(record, rep)
        record.shop_done = {}
        record.save()
    return ok


@transaction.atomic
def set_dish(record, di, mi, ii, dish_code):
    rep = report_for(record)
    if not rep.get('planObj') or _locate(rep, di, mi, ii) is None:
        return False
    ok = engine().set_dish(rep['ctx'], rep['planObj'], di, mi, ii, dish_code)
    if ok:
        engine().reevaluate(rep)
        _fill(record, rep)
        record.shop_done = {}
        record.save()
    return ok


def candidates(record, di, mi, ii):
    """Các món người dùng được chọn thay cho món ở vị trí này (chỉ món đã qua bộ lọc an toàn)."""
    rep = report_for(record)
    it = _locate(rep, di, mi, ii)
    if it is None:
        return None, []
    eng, ctx = engine(), rep['ctx']
    pr, P = ctx.pr, ctx.input['people']
    out = []
    for d in ctx.F['allowed'][it['role']]:
        n = eng.dish_n(d)
        cost = eng.cost_of(d, 1, P, ctx.stock, pr.unit)[0] / P
        used = [d['id']] and sum(1 for day in rep['planObj']['days'] for m in day['meals'] for x in m['items'] if x['d'] == d['id'])
        free = any(ctx.stock.get(i, 0) > 0 for i, _q in d['items'])
        out.append({'dish': d, 'kcal': n['k'], 'protein': n['p'], 'cost': cost, 'used': used, 'cur': d['id'] == it['d'], 'has_stock': free})
    out.sort(key=lambda r: (not r['cur'], r['cost']))
    return it, out
