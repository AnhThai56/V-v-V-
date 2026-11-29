"""Thực đơn cho bếp ăn tập thể 50 đến 500 suất mỗi bữa, dùng lại engine của hộ gia đình.

Khác hộ gia đình:
  - Không tính Mifflin cho từng người: năng lượng mỗi suất do bếp trưởng/chuyên gia dinh dưỡng đặt (đặc biệt với trường học).
  - Không có tủ lạnh cá nhân; lượng nguyên liệu nhân theo số suất; đơn nhập hàng gộp theo nhà cung cấp rẻ nhất cho từng món.
"""
import csv
import io
from datetime import date

from apps.catalog.catalog import get_catalog
from apps.planner import services as planner_services
from apps.planner.engine import GOALS
from apps.shopping import optimizer
from apps.web import fmt

from .models import KitchenPlan

MIN_PORTIONS, MAX_PORTIONS = 50, 500
SLOT = {'sang': 'Sáng', 'trua': 'Trưa', 'toi': 'Chiều/Tối', 'nhe': 'Ăn nhẹ'}


def kitchen_input(k, today):
    n = max(1, min(3, k.meals_per_day))
    shares = planner_services.engine().meal_shares(n, False)
    main = 0
    for v in shares.values():
        main += v
    kcal = k.kcal_per_portion * n / main                       # năng lượng cả ngày sao cho mỗi bữa chính đạt mức đã đặt
    ratio = GOALS['normal']['ratio']
    targets = {'bmr': 0, 'tdee': 0, 'actF': 1, 'kcal': kcal, 'floorApplied': False, 'p': kcal * ratio['p'] / 4, 'f': kcal * ratio['f'] / 9,
               'c': kcal * ratio['c'] / 4, 'fib': 20, 'ratio': ratio}
    portions = max(MIN_PORTIONS, min(MAX_PORTIONS, k.portions))
    days = max(1, min(14, k.days))
    return {
        'budget': k.budget_per_portion * portions * n * days, 'days': days, 'meals': n, 'snack': False, 'region': k.region,
        'start': today.isoformat(), 'members': [], 'people': portions, 'goal': 'normal', 'profile': None, 'targets': targets,
        'allergies': list(k.allergies or []), 'strict': True, 'style': k.style, 'prefs': {}, 'tolerance': 0, 'useMarket': True,
    }


def run_and_save(k, seed=1, today=None):
    today = today or date.today()
    inp = kitchen_input(k, today)
    rep = planner_services.engine().run(inp, [], seed, today)
    status = 'ok' if (rep['feasible'] and not rep['missing']) else ('missing' if rep['missing'] else 'infeasible')
    ev = rep.get('ev')
    plan = KitchenPlan(kitchen=k, input=inp, plan=rep.get('planObj'), seed=seed, today=today, status=status)
    if ev:
        plan.purchase_total = ev['totals']['purchase']
        plan.cost_per_portion = ev['totals']['purchase'] / (inp['people'] * inp['meals'] * inp['days'])
    plan.save()
    return plan, rep


def report_for(plan):
    return planner_services.engine().run(plan.input, [], plan.seed, plan.today, saved=plan.plan)


def build(plan, rep, cat):
    inp = rep['input']
    P, meals_n, days_n = inp['people'], inp['meals'], inp['days']
    vm = {'plan': plan, 'inp': inp, 'status': plan.status, 'portions': P, 'min_cash': rep.get('minCash'), 'missing': rep.get('missing')}
    ev = rep.get('ev')
    if not ev:
        return vm
    T, pr = rep['T'], rep['ctx'].pr
    tot = ev['totals']
    portions_total = P * meals_n * days_n
    vm['budget'] = inp['budget']
    vm['purchase'] = tot['purchase']
    vm['cost_per_portion'] = tot['purchase'] / portions_total
    vm['budget_per_portion'] = inp['budget'] / portions_total
    vm['kcal_main'] = ev['nutAvg']['k'] / meals_n if meals_n else 0
    vm['protein_day'] = ev['nutAvg']['p']
    days = []
    for d in ev['days']:
        meals = []
        for m in d['meals']:
            meals.append({'label': SLOT[m['slot']], 'kcal': m['n']['k'], 'cost_portion': m['cost'] / P,
                          'items': [{'name': cat.dish[it['d']]['name'], 'role': it['role'], 'code': it['d'], 'total_kg': None} for it in m['items']]})
        days.append({'label': f"{['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật'][d['date'].weekday()]}, {d['date'].day}/{d['date'].month}",
                     'meals': meals, 'cost_portion': d['cost'] / P})
    vm['days'] = days
    split = optimizer.best_split(cat, pr, ev['shop'], online_only=False)
    by_sup = []
    if split:
        for g in split['groups']:
            rows = []
            for it in g['items']:
                ing = cat.ing[it['id']]
                rows.append({'name': ing['name'], 'qty': fmt.qty(ing, it['buy']), 'price': it['price'], 'cat': cat.cat_label[ing['cat']]})
            by_sup.append({'name': g['name'], 'subtotal': g['subtotal'], 'rows': rows})
    vm['orders'] = by_sup
    vm['order_total'] = split['total'] if split else tot['purchase']
    vm['order_saving'] = tot['purchase'] - vm['order_total']
    return vm


def purchase_csv(plan, rep, cat):
    """Đơn nhập hàng gộp theo nhà cung cấp rẻ nhất cho từng món (CSV, mở được bằng Excel)."""
    ev, pr = rep['ev'], rep['ctx'].pr
    split = optimizer.best_split(cat, pr, ev['shop'], online_only=False)
    out = io.StringIO()
    out.write('﻿')
    w = csv.writer(out)
    w.writerow(['Nhà cung cấp', 'Nhóm hàng', 'Nguyên liệu', 'Số lượng cần mua', 'Thành tiền (VND)'])
    for g in split['groups']:
        for it in g['items']:
            ing = cat.ing[it['id']]
            w.writerow([g['name'], cat.cat_label[ing['cat']], ing['name'], fmt.qty(ing, it['buy']), round(it['price'])])
    return out.getvalue()
