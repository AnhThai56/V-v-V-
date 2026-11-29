"""Quản lý giá lấy từ web: bảng phủ giá, chọn mục cần làm mới, duyệt báo giá, nhập tay.

Giá luôn là PriceQuote có nguồn, ngày và trạng thái. Engine chỉ dùng báo giá "ok" mới nhất của từng cặp (nguyên liệu, nhà bán);
"web" nghĩa là báo giá do AI tìm trên web (kind=ai) hoặc nhân viên nhập tay có nguồn (kind=manual), khác với giá mẫu (kind=seed).
"""
from datetime import date

from django.utils import timezone

from .catalog import reset_cache
from .models import Ingredient, PriceQuote, PriceSettings, Supplier

WEB_KINDS = ('ai', 'manual')
SCOPES = [('missing', 'Chỉ giá còn là giá mẫu'), ('stale', 'Giá mẫu và giá quá hạn'), ('all', 'Tất cả')]


def snapshot(today=None):
    """Bảng phủ giá: mỗi (nguyên liệu, nhà bán) có báo giá dùng được mới nhất, tuổi, loại nguồn, số báo giá chờ duyệt."""
    today = today or date.today()
    ps = PriceSettings.get()
    sups = list(Supplier.objects.filter(active=True))
    latest, web, pending = {}, {}, {}
    for q in PriceQuote.objects.filter(supplier__active=True).order_by('-observed_on', '-id').select_related('supplier'):
        key = (q.ingredient_id, q.supplier_id)
        if q.status == 'ok':
            cur = latest.get(key)
            if cur is None or (cur.kind == 'seed' and q.kind != 'seed'):      # cùng quy tắc với loader: giá web hơn giá mẫu
                latest[key] = q
            if q.kind in WEB_KINDS:
                web.setdefault(key, q)
        elif q.status == 'review':
            pending[key] = pending.get(key, 0) + 1
    rows = []
    stats = {'pairs': 0, 'web': 0, 'sample': 0, 'stale': 0, 'missing': 0}
    for ing in Ingredient.objects.select_related('cat'):
        cells, flags = [], set()
        for s in sups:
            key = (ing.id, s.id)
            q = latest.get(key)
            cell = {'sup': s, 'q': q, 'pending': pending.get(key, 0), 'age': None, 'stale': False, 'web': key in web, 'fetchable': bool(s.site)}
            if q:
                cell['age'] = (today - q.observed_on).days
                cell['stale'] = cell['age'] > ps.stale_days
            if s.site:                                  # chỉ tính các nơi AI có thể tìm trên web
                stats['pairs'] += 1
                if not q:
                    stats['missing'] += 1
                    flags.add('missing')
                elif key in web:
                    stats['web'] += 1
                else:
                    stats['sample'] += 1
                    flags.add('sample')
                if q and cell['stale']:
                    stats['stale'] += 1
                    flags.add('stale')
            if cell['pending']:
                flags.add('pending')
            cells.append(cell)
        rows.append({'ing': ing, 'cells': cells, 'flags': flags, 'unit': 'cái' if ing.price_per == 1 else ('kg' if ing.unit == 'g' else 'lít')})
    stats['pending'] = PriceQuote.objects.filter(status='review').count()
    stats['rejected'] = PriceQuote.objects.filter(status='rejected').count()
    last = PriceQuote.objects.filter(kind='ai').order_by('-created_at').first()
    return {'rows': rows, 'sups': sups, 'stats': stats, 'ps': ps, 'last_ai': last.created_at if last else None}


def refresh_pairs(scope='missing', supplier_codes=None, limit=30, today=None):
    """Chọn các cặp (mã nguyên liệu, mã nhà bán) cần tìm giá, ưu tiên: chưa có giá web → quá hạn lâu nhất → còn lại."""
    snap = snapshot(today)
    want = set(supplier_codes or [])
    out = []
    for r in snap['rows']:
        for c in r['cells']:
            if not c['fetchable'] or (want and c['sup'].code not in want):
                continue
            if not c['q'] or not c['web']:
                pri = 0
            elif c['stale']:
                pri = 1
            else:
                pri = 2
            if (scope == 'missing' and pri > 0) or (scope == 'stale' and pri > 1):
                continue
            out.append((pri, -(c['age'] or 0), r['ing'].order, r['ing'].code, c['sup'].code))
    out.sort()
    return [[o[3], o[4]] for o in out[:limit]]


def count_by_scope(supplier_codes=None):
    return {k: len(refresh_pairs(k, supplier_codes, limit=10 ** 6)) for k, _ in SCOPES}


def review(quote_ids, action, user):
    """Duyệt hoặc từ chối hàng loạt các báo giá."""
    status = 'ok' if action == 'approve' else 'rejected'
    n = PriceQuote.objects.filter(pk__in=quote_ids, status__in=('review', 'ok', 'rejected')).update(status=status, reviewed_by=user, reviewed_at=timezone.now())
    reset_cache()
    return n


def add_manual(ing, sup, price, on, url, note, user):
    q = PriceQuote.objects.create(ingredient=ing, supplier=sup, price=price, observed_on=on, kind='manual', status='ok', source_url=url[:500],
                                  source_title='Nhập tay', note=note[:300], reviewed_by=user, reviewed_at=timezone.now())
    return q


def history_chart(quotes, sups):
    """Biểu đồ đường lịch sử giá theo nhà bán (giữ giá gần nhất qua các ngày, chỉ dùng báo giá đã duyệt)."""
    ok = [q for q in quotes if q.status == 'ok']
    dates = sorted({q.observed_on for q in ok})
    if len(dates) < 3:
        return None
    colors = ['var(--c-p)', 'var(--c-f)', 'var(--c-c)', 'var(--warn-c)', 'var(--bar)']
    series = []
    for k, s in enumerate(sups):
        pts = sorted([q for q in ok if q.supplier_id == s.id], key=lambda q: q.observed_on)
        if not pts:
            continue
        vals, cur, i = [], pts[0].price, 0
        for d in dates:
            while i < len(pts) and pts[i].observed_on <= d:
                cur = pts[i].price
                i += 1
            vals.append(round(cur))
        series.append({'name': s.name, 'values': vals, 'color': colors[k % len(colors)], 'markers': True})
    if not series:
        return None
    return {'type': 'line', 'h': 220, 'labels': [f'{d.day}/{d.month}' for d in dates], 'series': series, 'fmtY': 'k',
            'label': 'Lịch sử giá theo nơi bán', 'legend': [{'name': s['name'], 'color': s['color']} for s in series]}
