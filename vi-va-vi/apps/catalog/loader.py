"""Đọc cơ sở dữ liệu thành dict cùng dạng với file seed (xem catalog.py)."""
from datetime import date

from .models import (Allergen, Category, Dish, Ingredient, MarketNews, PriceQuote, Region, StorageClass, Supplier)


def load_data():
    today = date.today()
    suppliers = [{'id': s.code, 'name': s.name, 'bias': s.bias, 'online': s.online, 'site': s.site,
                  'commission': float(s.commission_rate), 'cart_url': s.cart_url}
                 for s in Supplier.objects.filter(active=True)]
    sup_order = [s['id'] for s in suppliers]
    regions = [{'id': r.code, 'name': r.name, 'mul': r.mul} for r in Region.objects.all()]
    cats = [{'id': c.code, 'label': c.label} for c in Category.objects.all()]
    storage = {}
    for st in StorageClass.objects.all():
        row = {'name': st.name, 'tip': st.tip}
        for k in ('kho', 'mat', 'dong'):
            if getattr(st, k) is not None:
                row[k] = getattr(st, k)
        storage[st.code] = row
    allergens = [{'id': a.code, 'name': a.name, 'hidden': a.hidden, 'cross': a.cross} for a in Allergen.objects.all()]

    # báo giá mới nhất còn dùng được cho từng cặp (nguyên liệu, nhà bán)
    latest = {}
    for q in (PriceQuote.objects.filter(status='ok', supplier__active=True)
              .select_related('supplier', 'ingredient').order_by('-observed_on', '-id')):
        key = (q.ingredient.code, q.supplier.code)
        cur = latest.get(key)
        # báo giá mới nhất; giá lấy từ web (AI hoặc nhập tay) luôn được ưu tiên hơn giá mẫu, dù giá mẫu có ngày mới hơn
        if cur is None or (cur.kind == 'seed' and q.kind != 'seed'):
            latest[key] = q

    ing = []
    for i in Ingredient.objects.select_related('cat', 'store'):
        prices, upd, meta = {}, {}, {}
        for sid in sup_order:
            q = latest.get((i.code, sid))
            if q:
                prices[sid] = q.price
                upd[sid] = max(0, (today - q.observed_on).days)
                meta[sid] = {'on': q.observed_on.isoformat(), 'url': q.source_url, 'kind': q.kind, 'title': q.source_title}
        if not prices and sup_order:
            prices[sup_order[0]] = float(i.base_price)
            upd[sup_order[0]] = 0
        ing.append({
            'id': i.code, 'name': i.name, 'cat': i.cat.code, 'store': i.store.code, 'kind': i.kind, 'u': i.unit,
            'grams': i.grams, 'pricePer': i.price_per, 'base': i.base_price, 'step': i.step,
            'n': {'k': i.kcal, 'p': i.protein, 'f': i.fat, 'c': i.carb, 'fb': i.fiber},
            'al': list(i.allergens), 'may': list(i.may_contain), 'hidden': i.hidden,
            'prices': prices, 'upd': upd, 'meta': meta,
        })

    dishes = []
    for d in Dish.objects.filter(status='approved').prefetch_related('items__ingredient'):
        dishes.append({'id': d.code, 'name': d.name, 'grp': d.grp, 'sub': d.sub, 'src': d.src,
                       'items': [[it.ingredient.code, it.qty] for it in d.items.all()], 'steps': d.steps,
                       'source_url': d.source_url})
    news = [{'id': n.code, 'short': n.short, 'daysAgo': n.days_ago, 'tag': n.tag, 'title': n.title, 'body': n.body,
             'ids': list(n.ingredient_codes), 'pct': n.pct} for n in MarketNews.objects.all()]

    return {
        'suppliers': suppliers, 'regions': regions, 'cats': cats, 'storage': storage,
        'loc_label': {'kho': 'Nhiệt độ phòng', 'mat': 'Ngăn mát', 'dong': 'Ngăn đông'},
        'allergens': allergens, 'ing': ing, 'dishes': dishes,
        'groups': {'tb': 'Tinh bột', 'man': 'Món mặn', 'rau': 'Rau / canh', 'sang': 'Bữa sáng', 'nhe': 'Ăn nhẹ'},
        'activity': [{'id': 'it', 'f': 1.2, 'label': 'Ít vận động (ngồi nhiều)'},
                     {'id': 'nhe', 'f': 1.375, 'label': 'Vận động nhẹ (1–3 buổi/tuần)'},
                     {'id': 'vua', 'f': 1.55, 'label': 'Vận động vừa (3–5 buổi/tuần)'},
                     {'id': 'nhieu', 'f': 1.725, 'label': 'Vận động nhiều (6–7 buổi/tuần)'}],
        'news': news, 'posts': [], 'version': f'db-{len(latest)}-{len(dishes)}',
    }
