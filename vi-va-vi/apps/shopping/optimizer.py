"""So giá danh sách đi chợ giữa các nhà bán và tối ưu mua nhiều cửa hàng (Premium).

Quy tắc phí giao hàng (giả định, giống bản demo gốc): nhà bán có giao online miễn phí từ 300.000đ, dưới mức đó tính 15.000đ.
Chợ truyền thống không giao hàng (tự đi chợ) nên không có phí giao.
Xếp hạng "rẻ nhất" CHỈ dựa trên tổng tiền hàng + phí giao. Tỉ lệ hoa hồng không tham gia vào việc xếp hạng.
"""
from itertools import combinations



def ship_rules():
    """(miễn phí giao từ bao nhiêu, phí giao khi dưới mức đó): đặt ở trang quản trị."""
    from apps.accounts.tiers import business
    b = business()
    return b['free_ship_from'], b['ship_fee']


def js_round(x):
    import math
    return math.floor(x + 0.5)


def line_price(cat, pr, ing_id, sid, qty_buy):
    """Tiền mua qty_buy đơn vị gốc của nguyên liệu ở nhà bán sid (giá đã nhân hệ số vùng và biến động thị trường)."""
    ing = cat.ing[ing_id]
    return qty_buy * pr.sup(ing_id)['all'][sid] / ing['pricePer']


def _fee(cat, sid, subtotal):
    s = cat.sup[sid]
    if not s['online'] or subtotal <= 0:
        return 0
    free_from, fee = ship_rules()
    return 0 if subtotal >= free_from else fee


def _items(shop):
    return [r for r in shop if r['buy'] > 0]


def supplier_rows(cat, pr, shop):
    """Tổng tiền nếu mua TOÀN BỘ danh sách ở từng nhà bán."""
    items = _items(shop)
    rows = []
    for s in cat.suppliers:
        sid = s['id']
        sub = 0
        newest = 0
        for r in items:
            if sid in pr.sup(r['id'])['all']:
                sub += line_price(cat, pr, r['id'], sid, r['buy'])
        for r in items:
            newest = max(newest, cat.ing[r['id']]['upd'].get(sid, 0))
        sub = js_round(sub)
        fee = _fee(cat, sid, sub)
        rows.append({'id': sid, 'name': s['name'], 'online': s['online'], 'site': s['site'], 'subtotal': sub, 'fee': fee,
                     'total': sub + fee, 'upd': newest, 'commission': s.get('commission', 0)})
    best = min(rows, key=lambda r: r['total'])
    for r in rows:
        r['best'] = r is best
        r['diff'] = r['total'] - best['total']
    return rows


def best_single(rows, online_only=True):
    """Nhà bán rẻ nhất để đặt mua một giỏ (chỉ nhà bán có đặt online mới đặt được)."""
    pool = [r for r in rows if r['online']] if online_only else rows
    return min(pool, key=lambda r: r['total']) if pool else None


def best_split(cat, pr, shop, online_only=True):
    """Chọn tập nhà bán và chia từng món về nhà bán rẻ nhất trong tập đó sao cho tổng (hàng + phí giao) thấp nhất.
    Thử toàn bộ các tập con (tối đa 15 tập với 4 nhà bán) nên kết quả là tối ưu thật, không phải gần đúng."""
    items = _items(shop)
    sids = [s['id'] for s in cat.suppliers if (s['online'] or not online_only)]
    best = None
    for k in range(1, len(sids) + 1):
        for subset in combinations(sids, k):
            groups = {sid: [] for sid in subset}
            sub = {sid: 0 for sid in subset}
            for r in items:
                cand = [sid for sid in subset if sid in pr.sup(r['id'])['all']]
                if not cand:
                    break
                pick = min(cand, key=lambda sid: pr.sup(r['id'])['all'][sid])
                amount = line_price(cat, pr, r['id'], pick, r['buy'])
                groups[pick].append({'id': r['id'], 'buy': r['buy'], 'price': amount})
                sub[pick] += amount
            else:
                total = 0
                out = []
                for sid in subset:
                    if not groups[sid]:
                        continue
                    st = js_round(sub[sid])
                    fee = _fee(cat, sid, st)
                    out.append({'id': sid, 'name': cat.sup[sid]['name'], 'subtotal': st, 'fee': fee, 'items': groups[sid]})
                    total += st + fee
                if best is None or total < best['total'] - 1e-9 or (abs(total - best['total']) <= 1e-9 and len(out) < len(best['groups'])):
                    best = {'total': total, 'groups': out}
    return best


def cheapest_online_basket(cat, pr, shop):
    """Giỏ của nhà bán online rẻ nhất: danh sách món, tiền hàng và phí giao."""
    rows = supplier_rows(cat, pr, shop)
    b = best_single(rows)
    if not b:
        return None
    items = []
    for r in _items(shop):
        items.append({'id': r['id'], 'buy': r['buy'], 'price': line_price(cat, pr, r['id'], b['id'], r['buy'])})
    return {'id': b['id'], 'name': b['name'], 'subtotal': b['subtotal'], 'fee': b['fee'], 'items': items}
