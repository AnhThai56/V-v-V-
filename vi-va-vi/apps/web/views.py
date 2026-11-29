from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from apps.accounts.tiers import COMPARE_ROWS, TIERS, business, kitchen_tiers, premium_price
from apps.catalog.catalog import get_catalog
from apps.planner import services as plan_services
from apps.web import fmt


def _pricing_ctx():
    """Giá, hạn mức và gói bếp ăn lấy từ cơ sở dữ liệu (sửa ở trang quản trị)."""
    kt = kitchen_tiers()
    return {'free': TIERS['free'], 'premium': TIERS['premium'], 'rows': COMPARE_ROWS, 'premium_price': premium_price(),
            'kitchen_tiers': kt, 'kitchen_from': kt[0]['price_vnd'], 'biz': business()}


@never_cache
def healthz(request):
    """Kiểm tra sức khỏe cho Docker và bộ cân bằng tải: trả 200 khi web và cơ sở dữ liệu đều trả lời, 503 khi cơ sở dữ liệu lỗi."""
    try:
        with connection.cursor() as c:
            c.execute('SELECT 1')
            c.fetchone()
    except Exception:
        return JsonResponse({'ok': False, 'db': False}, status=503)
    return JsonResponse({'ok': True, 'db': True})


def landing(request):
    return render(request, 'web/landing.html', {'nav': 'home', **_pricing_ctx()})


def pricing(request):
    return render(request, 'web/pricing.html', {'nav': 'pricing', **_pricing_ctx()})


def method(request):
    """Dữ liệu và phương pháp: nguồn số liệu, công thức, bảng giá, bảng món, nguồn ảnh."""
    cat = get_catalog()
    eng = plan_services.engine()
    pr = eng.pricer({'region': 'hcm', 'useMarket': False})
    tab = request.GET.get('tab', 'phuong-phap')
    ing_rows = []
    for i in cat.ing.values():
        meta = i.get('meta', {})
        sup = pr.sup(i['id'])
        ing_rows.append({'ing': i, 'cat': cat.cat_label[i['cat']], 'unit': fmt.per_unit(i), 'prices': [(s['name'], i['prices'].get(s['id']), i['upd'].get(s['id']), meta.get(s['id'], {})) for s in cat.suppliers if s['id'] in i['prices']],
                         'best': cat.sup[sup['id']]['name']})
    dish_rows = []
    for d in cat.dishes:
        n = eng.dish_n(d)
        cost = 0
        for iid, q in d['items']:
            cost += q * pr.unit(iid)
        dish_rows.append({'d': d, 'grp': cat.groups[d['grp']], 'kcal': n['k'], 'protein': n['p'], 'cost': cost})
    from apps.catalog.models import PriceQuote
    ai_quotes = PriceQuote.objects.filter(kind='ai', status='ok').count()
    return render(request, 'web/method.html', {
        'nav': 'method', 'tab': tab, 'tabs': [('phuong-phap', 'Phương pháp'), ('gia', 'Bảng giá'), ('mon', 'Món ăn'), ('di-ung', 'Dị ứng'),
                                               ('han-dung', 'Hạn dùng'), ('anh', 'Nguồn ảnh')], 'ing_rows': ing_rows,
        'dish_rows': dish_rows, 'allergens': cat.allergens, 'storage': cat.storage,
        'loc_label': cat.loc_label, 'n_ing': len(cat.ing), 'n_dish': len(cat.dishes), 'ai_quotes': ai_quotes,
        'suppliers': cat.suppliers,
    })
