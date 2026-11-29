"""Chuyển báo cáo của engine thành dữ liệu để template hiển thị (không tính toán nghiệp vụ ở đây, chỉ trình bày)."""
import math

from apps.shopping import optimizer
from apps.web import fmt

from .engine import GOALS, bmi, bmi_class

SLOT = {'sang': 'Bữa sáng', 'trua': 'Bữa trưa', 'toi': 'Bữa tối', 'nhe': 'Ăn nhẹ'}
ROLE = {'tb': 'Tinh bột', 'man': 'Món mặn', 'rau': 'Rau, canh', 'sang': 'Bữa sáng', 'nhe': 'Ăn nhẹ'}
DOW = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']
STYLE = {'man': 'ăn mặn', 'chay': 'chay trứng sữa', 'thuanchay': 'thuần chay'}
GROUP_LABEL = {'tb': 'tinh bột', 'man': 'món mặn', 'rau': 'rau, canh', 'sang': 'bữa sáng', 'nhe': 'ăn nhẹ'}
ALN_SHORT = {'haisan': 'hải sản', 'ca': 'cá', 'trung': 'trứng', 'sua': 'sữa', 'dau_phong': 'đậu phộng', 'dau_nanh': 'đậu nành',
             'gluten': 'gluten', 'me': 'mè', 'hat': 'các loại hạt'}


def day_label(d):
    return f'{DOW[d.weekday()]}, {d.day}/{d.month}'


def slot_label(slot, meals):
    return 'Bữa chính' if slot == 'toi' and int(meals) == 1 else SLOT[slot]


def status_of(rep):
    if rep.get('blocked'):
        return {'id': 'blocked', 'label': 'Từ chối lập thực đơn', 'tone': 'bad'}
    if rep['missing']:
        return {'id': 'missing', 'label': 'Dữ liệu chưa đủ', 'tone': 'warn'}
    if not rep['feasible']:
        return {'id': 'infeasible', 'label': 'Ngân sách không đủ', 'tone': 'bad'}
    p, b = rep['ev']['totals']['purchase'], rep['input']['budget']
    if p > b:
        return {'id': 'over', 'label': 'Vượt nhẹ ngân sách', 'tone': 'warn'}
    if p >= 0.92 * b:
        return {'id': 'near', 'label': 'Sát ngân sách', 'tone': 'warn'}
    return {'id': 'ok', 'label': 'Trong ngân sách', 'tone': 'ok'}


def member_rows(rep):
    T, inp = rep['T'], rep['input']
    rows = []
    for i, m in enumerate(inp['members']):
        per = T['per'][i]
        b = bmi(m['weight'], m['height'])
        rows.append({'name': (m['name'] or '').strip() or f'Người {i + 1}', 'sex': m['sex'], 'age': m['age'], 'bmi': round(b, 1),
                     'bmi_label': bmi_class(b)['label'], 'goal': GOALS[m['goal']]['label'], 'bmr': per['bmr'], 'tdee': per['tdee'],
                     'kcal': per['kcal'], 'floor': per['floorApplied'], 'share': T['share'][i]})
    return rows


def build(record, rep, cat, limits, user_is_premium=False):
    inp, T = rep['input'], rep['T']
    vm = {'rec': record, 'inp': inp, 'T': T, 'status': status_of(rep), 'rep_blocked': bool(rep.get('blocked')),
          'members': member_rows(rep), 'style': STYLE.get(inp['style'], ''), 'premium': user_is_premium}
    vm['allergy_names'] = [ALN_SHORT.get(a, a) for a in inp['allergies']]
    if rep.get('blocked'):
        vm['blocked'] = rep['blocked']
        return vm
    vm['missing'] = [GROUP_LABEL.get(g, g) for g in rep['missing']]
    vm['allowed_count'] = rep['allowedCount']
    vm['removed_count'] = len(rep['ctx'].F['removed'])
    vm['hidden_hits'] = rep['hiddenHits']
    if rep['missing']:
        return vm
    vm['min_cash'] = rep['minCash']
    vm['min_total'] = rep['minTotal']
    vm['need_budget'] = int(math.ceil(rep['minCash'] / 1000.0) * 1000)
    if not rep['feasible']:
        return vm

    ev, pr = rep['ev'], rep['ctx'].pr
    coverage = rep['ctx'].coverage
    meals_n = int(inp['meals'])
    tk = T['kcal'] * coverage
    vm['target'] = {'k': tk, 'p': T['p'] * coverage, 'f': T['f'] * coverage, 'c': T['c'] * coverage, 'fb': T['fib'] * coverage}
    # ----- thực đơn
    days = []
    for d in ev['days']:
        meals = []
        for mi, m in enumerate(d['meals']):
            items = []
            for ii, it in enumerate(m['items']):
                dish = cat.dish[it['d']]
                items.append({'di': d['i'], 'mi': mi, 'ii': ii, 'code': dish['id'], 'name': dish['name'], 'role': it['role'],
                              'role_label': ROLE[it['role']], 's': it['s'], 'scaled': abs(it['s'] - 1) > 1e-9,
                              'portion': fmt.num(it['s'], 2), 'cost': it['cost'], 'free': it['free'], 'kcal': it['n']['k'], 'protein': it['n']['p']})
            meals.append({'mi': mi, 'slot': m['slot'], 'label': slot_label(m['slot'], meals_n), 'cost': m['cost'], 'kcal': m['n']['k'], 'items': items})
        days.append({'i': d['i'], 'label': day_label(d['date']), 'date': d['date'], 'cost': d['cost'], 'kcal': d['n']['k'], 'meals': meals,
                     'over': d['n']['k'] > tk * 1.1, 'under': d['n']['k'] < tk * 0.9})
    vm['days'] = days
    # ----- tổng quan
    tot = ev['totals']
    vm['stats'] = {'purchase': tot['purchase'], 'budget': inp['budget'], 'left': inp['budget'] - tot['purchase'], 'kcal': ev['nutAvg']['k'],
                   'distinct': ev['distinct'], 'free': tot['free'], 'portions': rep['portions'], 'dishes_total': rep['allowedCount']}
    vm['retried'], vm['fallback_min'], vm['tight'] = rep['retried'], rep['fallbackMin'], rep['tight']
    # ----- dinh dưỡng
    avg = ev['nutAvg']
    tgt = vm['target']
    vm['nut'] = {'avg': avg, 'target': tgt, 'pct': {k: (avg[k] / tgt[k] * 100 if tgt[k] else 0) for k in ('k', 'p', 'f', 'c', 'fb')},
                 'ratio_actual': _ratio(avg), 'ratio_target': T['ratio'], 'days_over': [d['label'] for d in days if d['over']],
                 'days_under': [d['label'] for d in days if d['under']]}
    low_protein = avg['p'] < tgt['p'] * 0.9
    vm['nut']['low_protein'] = low_protein
    for r in vm['members']:
        r['intake'] = avg['k'] * r['share']
    # ----- tài chính
    by_cat = [{'label': cat.cat_label[c], 'value': v, 'text': fmt.vnd(v)} for c, v in ev['byCat'].items() if v > 0]
    by_cat.sort(key=lambda r: -r['value'])
    vm['money'] = {**tot, 'by_cat': by_cat, 'fridge_value': rep['fridgeValue'], 'min_cash': rep['minCash'],
                   'saving_vs_budget': inp['budget'] - tot['purchase']}
    # ----- đi chợ
    groups = {}
    for r in ev['shop']:
        ing = cat.ing[r['id']]
        sup = pr.sup(r['id'])
        best_name = cat.sup[sup['id']]['name']
        groups.setdefault(r['cat'], []).append({
            'id': r['id'], 'name': ing['name'], 'need': fmt.qty(ing, r['need']), 'have': fmt.qty(ing, r['have']) if r['have'] > 0 else '',
            'buy': fmt.qty(ing, r['buy']) if r['buy'] > 0 else '', 'buy_raw': r['buy'], 'cost': r['cost'], 'leftover': fmt.qty(ing, r['leftover']) if r['leftover'] > 1e-6 else '',
            'best': best_name, 'unit_label': f"{fmt.vnd(sup['price'])}/{fmt.per_unit(ing)}", 'all_in_stock': r['buy'] <= 0,
            'done': bool((record.shop_done or {}).get(r['id']))})
    vm['shop'] = [{'cat': c, 'label': cat.cat_label[c], 'rows': groups[c]} for c in cat.cats if c in groups]
    vm['shop_total'] = tot['purchase']
    vm['fridge_used'] = [{'name': cat.ing[s['id']]['name'], 'have': fmt.qty(cat.ing[s['id']], s['have'])} for s in ev['fromFridge']]
    # ----- so giá nơi mua
    rows = optimizer.supplier_rows(cat, pr, ev['shop'])
    single = optimizer.best_single(rows)
    free_ship, ship_fee = optimizer.ship_rules()
    vm['prov'] = {'rows': rows, 'single': single, 'free_ship': free_ship, 'fee': ship_fee}
    split = optimizer.best_split(cat, pr, ev['shop'])
    vm['split'] = None
    if split and single:
        vm['split'] = {'total': split['total'], 'groups': split['groups'], 'saving': single['total'] - split['total'],
                       'stores': len(split['groups'])}
    vm['chart'] = _charts(vm, days, tk, avg, tgt)
    return vm


def _ratio(n):
    e = n['p'] * 4 + n['f'] * 9 + n['c'] * 4 or 1
    return {'p': n['p'] * 4 / e, 'f': n['f'] * 9 / e, 'c': n['c'] * 4 / e}


def _charts(vm, days, tk, avg, tgt):
    kcal = {'type': 'col', 'h': 200, 'labels': [d['label'].split(',')[1].strip() for d in days], 'values': [round(d['kcal']) for d in days],
            'target': round(tk), 'targetLabel': 'Mục tiêu', 'fmtY': 'num', 'over': [d['over'] for d in days], 'label': 'Năng lượng mỗi ngày so với mục tiêu',
            'tips': [[d['label'], f"{fmt.num(d['kcal'])} kcal mỗi người", f"Mục tiêu {fmt.num(tk)} kcal"] for d in days]}
    cost = {'type': 'col', 'h': 200, 'labels': kcal['labels'], 'values': [round(d['cost']) for d in days], 'fmtY': 'k', 'label': 'Chi phí nguyên liệu mỗi ngày',
            'tips': [[d['label'], fmt.vnd(d['cost'])] for d in days]}
    ra, rt = vm['nut']['ratio_actual'], vm['nut']['ratio_target']
    macro = {'type': 'stack', 'keys': [{'name': 'Đạm', 'color': 'var(--c-p)'}, {'name': 'Béo', 'color': 'var(--c-f)'}, {'name': 'Bột đường', 'color': 'var(--c-c)'}],
             'rows': [{'label': 'Thực đơn', 'values': [ra['p'], ra['f'], ra['c']]}, {'label': 'Khuyến nghị', 'values': [rt['p'], rt['f'], rt['c']]}]}
    cats = {'type': 'hbar', 'rows': [{'label': r['label'], 'value': r['value'], 'text': r['text'], 'color': 'var(--bar)'} for r in vm['money']['by_cat']]}
    return {'kcal': kcal, 'cost': cost, 'macro': macro, 'cats': cats}
