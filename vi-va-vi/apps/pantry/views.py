from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts import usage
from apps.catalog.catalog import get_catalog
from apps.catalog.models import Ingredient
from apps.planner import services

from .models import PantryItem
from .parser import Parser

_parser = {'cat': None, 'p': None}

SAMPLE = [('gao', 2000, 10), ('trung_ga', 6, 3), ('dau_an', 800, 20), ('nuoc_mam', 400, 20), ('nuoc_tuong', 300, 20), ('duong', 500, 20),
          ('muoi', 400, 20), ('tieu', 30, 20), ('toi', 150, 5), ('hanh_la', 50, 1), ('ca_chua', 300, 2), ('bi_do', 600, 3)]


def parser():
    cat = get_catalog()
    if _parser['cat'] is not cat:
        _parser['cat'], _parser['p'] = cat, Parser(cat)
    return _parser['p']


def _box_ctx(request, **extra):
    qs = request.user.pantry.select_related('ingredient')
    return {'items': list(qs[:12]), 'count': qs.count(), **extra}


def _add(user, ing, qty, loc=None, added=None):
    """Thêm hoặc cộng dồn: cùng nguyên liệu, cùng nơi cất, cùng ngày mua thì gộp thành một dòng."""
    eng = services.engine()
    added = added or date.today()
    loc = loc or eng.default_loc(ing.code)
    item = PantryItem.objects.filter(user=user, ingredient=ing, loc=loc, added=added).first()
    if item:
        item.qty = round(item.qty + qty, 1)
        item.save(update_fields=['qty'])
        return item
    return PantryItem.objects.create(user=user, ingredient=ing, qty=qty, added=added, loc=loc)


@login_required
@require_POST
def quick(request):
    """Gõ nhanh "6 quả trứng, 300g thịt ba rọi" rồi thêm vào tủ lạnh."""
    cat = get_catalog()
    limits = usage.profile_of(request.user).limits
    text = request.POST.get('text', '').strip()[:600]
    res = parser().parse(text)
    unknown = list(res['unknown'])
    if unknown:
        from apps.ai import services as ai_services
        extra, unknown = ai_services.pantry_fallback(request.user, unknown, cat)
        res['items'].extend(extra)
    left = limits['pantry_items'] - request.user.pantry.count()
    added, skipped = [], 0
    for it in res['items']:
        exists = request.user.pantry.filter(ingredient__code=it['id']).exists()
        if not exists and left <= 0:
            skipped += 1
            continue
        _add(request.user, Ingredient.objects.get(code=it['id']), it['q'])
        added.append(cat.ing[it['id']]['name'])
        if not exists:
            left -= 1
    note = ''
    if added:
        note = 'Đã thêm: ' + ', '.join(added) + '.'
    if unknown:
        note += ' Chưa hiểu: ' + '; '.join(unknown) + '.'
    if skipped:
        note += f' Tủ lạnh gói {limits["label"]} chứa tối đa {limits["pantry_items"]} loại, đã bỏ qua {skipped} món.'
    if not text:
        note = 'Hãy gõ nguyên liệu và số lượng, ví dụ: 6 quả trứng, 300g thịt ba rọi.'
    return render(request, 'pantry/_box.html', _box_ctx(request, note=note.strip()))


@login_required
def home(request):
    cat = get_catalog()
    profile = usage.profile_of(request.user)
    today = date.today()
    eng = services.engine()
    rows = []
    urgent = []
    for it in request.user.pantry.select_related('ingredient'):
        e = it.as_engine()
        st = eng.fridge_status(e, today)
        ing = cat.ing[it.ingredient.code]
        row = {'obj': it, 'status': st, 'expiry': eng.expiry(e), 'ing': ing, 'u': ing['u'], 'locs': eng.locs_for(it.ingredient.code)}
        rows.append(row)
        if st['left'] <= 2 and st['id'] != 'het' and ing['cat'] != 'giavi':
            urgent.append(row)
    if profile.limits['expiry_tracking']:
        rows.sort(key=lambda r: r['status']['left'])
    ideas = []
    if urgent and profile.limits['expiry_tracking']:
        ids = {r['obj'].ingredient.code for r in urgent}
        for d in cat.dishes:
            hit = [cat.ing[i]['name'] for i, _q in d['items'] if i in ids]
            if hit and d['grp'] in ('man', 'rau', 'sang'):
                ideas.append({'dish': d, 'uses': hit})
        ideas = ideas[:6]
    groups = []
    for c in cat.cats:
        groups.append((cat.cat_label[c], [i for i in cat.ing.values() if i['cat'] == c]))
    return render(request, 'pantry/home.html', {
        'nav': 'pantry', 'rows': rows, 'urgent': urgent, 'ideas': ideas, 'groups': groups, 'limits': profile.limits,
        'is_premium': profile.is_premium, 'count': len(rows), 'today': today, 'loc_label': cat.loc_label,
    })


@login_required
@require_POST
def add(request):
    cat = get_catalog()
    limits = usage.profile_of(request.user).limits
    ing = Ingredient.objects.filter(code=request.POST.get('ing', '')).first()
    try:
        qty = float(request.POST.get('qty', '').replace(',', '.'))
    except ValueError:
        qty = 0
    if not ing or qty <= 0:
        messages.error(request, 'Chọn nguyên liệu và nhập số lượng lớn hơn 0.')
        return redirect('pantry:home')
    if not request.user.pantry.filter(ingredient=ing).exists() and request.user.pantry.count() >= limits['pantry_items']:
        messages.error(request, f'Gói {limits["label"]} chứa tối đa {limits["pantry_items"]} loại nguyên liệu.')
        return redirect('pantry:home')
    try:
        added = date.fromisoformat(request.POST.get('added', '')) if request.POST.get('added') else date.today()
    except ValueError:
        added = date.today()
    loc = request.POST.get('loc')
    loc = loc if loc in services.engine().locs_for(ing.code) else None
    _add(request.user, ing, qty, loc, added)
    messages.success(request, f'Đã thêm {ing.name}.')
    return redirect('pantry:home')


@login_required
@require_POST
def update(request, pk):
    it = get_object_or_404(PantryItem, pk=pk, user=request.user)
    try:
        qty = float(request.POST.get('qty', '').replace(',', '.'))
    except ValueError:
        return redirect('pantry:home')
    if qty <= 0:
        it.delete()
    else:
        it.qty = round(qty, 1)
        it.save(update_fields=['qty'])
    return redirect('pantry:home')


@login_required
@require_POST
def delete(request, pk):
    get_object_or_404(PantryItem, pk=pk, user=request.user).delete()
    return redirect('pantry:home')


@login_required
@require_POST
def sample(request):
    """Khôi phục tủ lạnh mẫu (dùng để thử bản demo)."""
    request.user.pantry.all().delete()
    today = date.today()
    eng = services.engine()
    for code, qty, ago in SAMPLE:
        PantryItem.objects.create(user=request.user, ingredient=Ingredient.objects.get(code=code), qty=qty,
                                  added=today - timedelta(days=ago), loc=eng.default_loc(code))
    messages.success(request, 'Đã khôi phục tủ lạnh mẫu.')
    return redirect('pantry:home')
