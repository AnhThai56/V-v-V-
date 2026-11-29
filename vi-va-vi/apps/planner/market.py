"""Trang Thị trường: tin giá cả, bảng giá theo nhà bán (có ngày cập nhật và nguồn), biến động giá."""
from apps.web import fmt

from .engine import hash01


def _series(ing_id, now, weeks=8):
    """Lịch sử giá minh họa 8 tuần (tất định theo hash01); điểm cuối luôn là giá hiện tại."""
    vals = []
    for w in range(weeks - 1):
        vals.append(now * (1 + (hash01(f'{ing_id}w{w}') - 0.5) * 0.14))
    vals.append(now)
    return vals


def build_market(cat, eng, use_market, limits):
    pr_now = eng.pricer({'region': 'hcm', 'useMarket': use_market})
    pr_base = eng.pricer({'region': 'hcm', 'useMarket': False})
    names = {i['id']: i['name'] for i in cat.ing.values()}
    news = []
    for n in cat.news:
        news.append({**n, 'names': [names[i] for i in n['ids'] if i in names],
                     'tone': 'warn' if (n.get('pct') or 0) > 0 else 'ok' if (n.get('pct') or 0) < 0 else 'gray'})
    rows = []
    for ing in cat.ing.values():
        sup = pr_now.sup(ing['id'])
        base = pr_base.pack(ing['id'])
        now = pr_now.pack(ing['id'])
        meta = ing.get('meta', {})
        quotes = []
        for s in cat.suppliers:
            sid = s['id']
            if sid not in sup['all']:
                continue
            m = meta.get(sid, {})
            quotes.append({'sid': sid, 'name': s['name'], 'price': sup['all'][sid], 'upd': ing['upd'].get(sid, 0), 'best': sid == sup['id'],
                           'kind': m.get('kind', 'seed'), 'url': m.get('url', '')})
        rows.append({'id': ing['id'], 'name': ing['name'], 'cat': cat.cat_label[ing['cat']], 'unit': fmt.per_unit(ing), 'pack': now,
                     'change': (now / base - 1) * 100 if base else 0, 'quotes': quotes, 'best': cat.sup[sup['id']]['name'],
                     'best_price': sup['price'], 'pricePer': ing['pricePer']})
    moved = sorted([r for r in rows if abs(r['change']) > 0.05], key=lambda r: -abs(r['change']))[:4]
    colors = ['var(--c-p)', 'var(--c-f)', 'var(--c-c)', 'var(--warn-c)']
    chart = None
    if moved:
        labels = [f'T-{7 - i}' if i < 7 else 'Nay' for i in range(8)]
        series = []
        for k, r in enumerate(moved):
            vals = [round(v) for v in _series(r['id'], r['pack'])]
            series.append({'name': r['name'], 'values': vals, 'color': colors[k], 'markers': False, 'endLabel': r['name'], 'labelDy': 0})
        chart = {'type': 'line', 'h': 240, 'labels': labels, 'series': series, 'endLabels': False, 'fmtY': 'k', 'label': 'Biến động giá 8 tuần',
                 'legend': [{'name': s['name'], 'color': s['color']} for s in series]}
    return {'news': news, 'use_market': use_market, 'rows': rows, 'chart': chart, 'suppliers': cat.suppliers,
            'limits': limits}
