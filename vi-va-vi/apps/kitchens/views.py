from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import MockPayment
from apps.accounts.tiers import business, kitchen_tiers
from apps.catalog.catalog import get_catalog

from . import services
from .models import Kitchen, KitchenMember, KitchenPlan

PRESETS = {
    'school': dict(name='Căng-tin trường học', portions=200, meals_per_day=1, budget_per_portion=22000, kcal_per_portion=650, days=5),
    'dorm': dict(name='Bếp ăn ký túc xá', portions=300, meals_per_day=2, budget_per_portion=20000, kcal_per_portion=700, days=7),
    'industrial': dict(name='Bếp ăn khu công nghiệp', portions=500, meals_per_day=1, budget_per_portion=28000, kcal_per_portion=800, days=6),
    'mealprep': dict(name='Tiệm cơm healthy', portions=80, meals_per_day=1, budget_per_portion=35000, kcal_per_portion=600, days=5),
}


def _mine(user):
    return Kitchen.objects.filter(members__user=user).distinct()


def _get(request, pk):
    return get_object_or_404(_mine(request.user), pk=pk)


def _active(k):
    return bool(k.subscribed_until and k.subscribed_until >= date.today())


@login_required
def home(request):
    cat = get_catalog()
    return render(request, 'kitchens/home.html', {
        'nav': 'kitchen', 'kitchens': _mine(request.user), 'kinds': Kitchen.KINDS, 'presets': PRESETS,
        'prices': {t['key']: t['price_vnd'] for t in kitchen_tiers()}, 'allergens': cat.allergens, 'regions': cat.regions,
        'tiers': [(t['key'], t['label']) for t in kitchen_tiers()], 'trial_days': business()['kitchen_trial_days'],
    })


@login_required
@require_POST
def create(request):
    p = request.POST

    def num(k, d, lo, hi):
        try:
            return max(lo, min(hi, int(float(p.get(k, d)))))
        except ValueError:
            return d

    kind = p.get('kind') if p.get('kind') in dict(Kitchen.KINDS) else 'industrial'
    cat = get_catalog()
    k = Kitchen.objects.create(
        name=(p.get('name') or PRESETS[kind]['name'])[:120], kind=kind, owner=request.user,
        portions=num('portions', 100, services.MIN_PORTIONS, services.MAX_PORTIONS), meals_per_day=num('meals_per_day', 1, 1, 3),
        budget_per_portion=num('budget_per_portion', 25000, 5000, 200000), kcal_per_portion=num('kcal_per_portion', 700, 300, 1200),
        days=num('days', 5, 1, 14), allergies=[a for a in p.getlist('allergies') if a in {x['id'] for x in cat.allergens}],
        style=p.get('style') if p.get('style') in ('man', 'chay', 'thuanchay') else 'man',
        region=p.get('region') if p.get('region') in {r['id'] for r in cat.regions} else 'hcm',
        subscribed_until=date.today() + timedelta(days=business()['kitchen_trial_days']))     # dùng thử
    KitchenMember.objects.create(kitchen=k, user=request.user, role='owner')
    messages.success(request, f'Đã tạo bếp và bắt đầu dùng thử {business()["kitchen_trial_days"]} ngày.')
    return redirect('kitchens:detail', pk=k.pk)


@login_required
def detail(request, pk):
    k = _get(request, pk)
    cat = get_catalog()
    latest = k.plans.first()
    vm = None
    if latest:
        vm = services.build(latest, services.report_for(latest), cat)
    return render(request, 'kitchens/detail.html', {
        'nav': 'kitchen', 'k': k, 'vm': vm, 'active': _active(k), 'tiers': {t['key']: t['label'] for t in kitchen_tiers()},
        'tier_price': next(t['price_vnd'] for t in kitchen_tiers() if t['key'] == k.tier), 'days': business()['kitchen_days'], 'plans': k.plans.all()[:8],
    })


@login_required
@require_POST
def plan(request, pk):
    k = _get(request, pk)
    if not _active(k):
        messages.error(request, 'Gói bếp ăn đã hết hạn. Hãy gia hạn để tiếp tục lập thực đơn.')
        return redirect('kitchens:detail', pk=pk)
    if k.kind == 'school' and not k.nutritionist_signed:
        messages.warning(request, 'Căng-tin trường học: thực đơn cần chuyên gia dinh dưỡng duyệt trước khi áp dụng.')
    seed = (k.plans.first().seed + 1) if (k.plans.exists() and request.POST.get('again')) else 1
    services.run_and_save(k, seed)
    return redirect('kitchens:detail', pk=pk)


@login_required
@require_POST
def subscribe(request, pk):
    k = _get(request, pk)
    price = next(t['price_vnd'] for t in kitchen_tiers() if t['key'] == k.tier)
    days = business()['kitchen_days']
    MockPayment.objects.create(user=request.user, product=f'kitchen-{k.tier}', amount_vnd=price)
    start = max(date.today(), k.subscribed_until or date.today())
    k.subscribed_until = start + timedelta(days=days)
    k.save(update_fields=['subscribed_until'])
    messages.success(request, f'Đã gia hạn {days} ngày (thanh toán mô phỏng {price:,}đ, chưa trừ tiền thật).'.replace(',', '.'))
    return redirect('kitchens:detail', pk=pk)


@login_required
@require_POST
def sign(request, pk):
    k = _get(request, pk)
    k.nutritionist_signed = request.POST.get('signed') == '1'
    k.save(update_fields=['nutritionist_signed'])
    return redirect('kitchens:detail', pk=pk)


@login_required
def export_csv(request, pk, plan_id):
    k = _get(request, pk)
    p = get_object_or_404(KitchenPlan, pk=plan_id, kitchen=k)
    rep = services.report_for(p)
    if not rep.get('ev'):
        raise Http404
    body = services.purchase_csv(p, rep, get_catalog())
    resp = HttpResponse(body, content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="don-nhap-hang-{k.pk}-{p.pk}.csv"'
    return resp
