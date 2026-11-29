import secrets
from collections import defaultdict
from datetime import date

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts import usage
from apps.catalog.catalog import get_catalog
from apps.catalog.models import Ingredient, Supplier
from apps.pantry.models import PantryItem
from apps.planner import services
from apps.planner.models import PlanRecord
from apps.web import fmt

from . import optimizer
from .models import CartHandoff


def _basket_items(cat, group, ev_shop):
    """Chuyển danh sách (id, buy, price) của một giỏ thành dòng hiển thị có tên và số lượng."""
    rows = []
    for r in group['items']:
        ing = cat.ing[r['id']]
        rows.append({'id': r['id'], 'name': ing['name'], 'qty': fmt.qty(ing, r['buy']), 'buy': r['buy'], 'price': round(r['price'])})
    return rows


def _make_handoff(user, record, cat, supplier_code, group, split_group=''):
    sup = Supplier.objects.get(code=supplier_code)
    rate = sup.commission_rate
    subtotal = group['subtotal']
    return CartHandoff.objects.create(
        user=user, plan=record, supplier=sup, ref_code='VV' + secrets.token_hex(4).upper(), items=_basket_items(cat, group, None),
        subtotal=subtotal, delivery_fee=group['fee'], commission_rate=rate, est_commission=int(round(float(rate) * subtotal)),
        split_group=split_group)


@login_required
@require_POST
def order(request, pk):
    """Nút "Đặt mua phương án rẻ nhất": chuyển danh sách đi chợ sang giỏ hàng nhà bán rẻ nhất (hoặc nhiều giỏ, Premium)."""
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    cat = get_catalog()
    profile = usage.profile_of(request.user)
    rep = services.report_for(record)
    if not rep.get('ev'):
        messages.error(request, 'Thực đơn này chưa có danh sách đi chợ.')
        return redirect('planner:plan', pk=pk)
    shop, pr = rep['ev']['shop'], rep['ctx'].pr
    if not [r for r in shop if r['buy'] > 0]:
        messages.info(request, 'Mọi nguyên liệu đã có đủ trong tủ lạnh, không cần đặt mua.')
        return redirect('planner:plan', pk=pk)
    mode = request.POST.get('mode', 'single')
    made = []
    if mode == 'split':
        if not profile.limits['multi_store']:
            messages.error(request, 'Tối ưu giá nhiều cửa hàng dành cho Premium.')
            return redirect('accounts:upgrade')
        best = optimizer.best_split(cat, pr, shop)
        grp = 'S' + secrets.token_hex(3).upper()
        for g in best['groups']:
            made.append(_make_handoff(request.user, record, cat, g['id'], g, split_group=grp))
    else:
        b = optimizer.cheapest_online_basket(cat, pr, shop)
        made.append(_make_handoff(request.user, record, cat, b['id'], b))
    if len(made) == 1:
        return redirect('shopping:cart', ref=made[0].ref_code)
    return redirect('shopping:home')


@login_required
def cart(request, ref):
    """Trang giỏ hàng của nhà bán (MÔ PHỎNG trong bản demo)."""
    h = get_object_or_404(CartHandoff.objects.select_related('supplier', 'plan'), ref_code=ref, user=request.user)
    return render(request, 'shopping/cart.html', {'nav': 'shop', 'h': h, 'total': h.subtotal + h.delivery_fee})


@login_required
@require_POST
def cart_action(request, ref):
    h = get_object_or_404(CartHandoff, ref_code=ref, user=request.user)
    act = request.POST.get('action')
    if act == 'open' and h.status == 'created':
        h.status = 'opened'
        h.save(update_fields=['status'])
    elif act == 'confirm' and h.status in ('created', 'opened'):
        # Giả lập đối tác báo đơn hoàn tất. Hàng đã mua tự vào tủ lạnh.
        h.status = 'confirmed'
        h.confirmed_at = timezone.now()
        h.save(update_fields=['status', 'confirmed_at'])
        eng = services.engine()
        for it in h.items:
            ing = Ingredient.objects.filter(code=it['id']).first()
            if ing:
                loc = eng.default_loc(ing.code)
                item = PantryItem.objects.filter(user=request.user, ingredient=ing, loc=loc, added=date.today()).first()
                if item:
                    item.qty = round(item.qty + it['buy'], 1)
                    item.save(update_fields=['qty'])
                else:
                    PantryItem.objects.create(user=request.user, ingredient=ing, qty=it['buy'], added=date.today(), loc=loc)
        if h.plan_id:
            PlanRecord.objects.filter(pk=h.plan_id).update(shopped=True)
        messages.success(request, 'Đối tác xác nhận đơn (mô phỏng). Hàng đã được thêm vào tủ lạnh.')
    elif act == 'cancel' and h.status != 'confirmed':
        h.status = 'cancelled'
        h.save(update_fields=['status'])
    return redirect('shopping:cart', ref=ref) if h.split_group == '' else redirect('shopping:home')


@login_required
def home(request):
    handoffs = request.user.handoffs.select_related('supplier', 'plan')[:30]
    latest = request.user.plans.filter(status='ok').first()
    profile = usage.profile_of(request.user)
    return render(request, 'shopping/home.html', {'nav': 'shop', 'handoffs': handoffs, 'latest': latest, 'limits': profile.limits})


@login_required
def analytics(request):
    """Phân tích chi tiêu theo tháng (Premium)."""
    profile = usage.profile_of(request.user)
    ctx = {'nav': 'shop', 'limits': profile.limits}
    if not profile.limits['monthly_analytics']:
        return render(request, 'shopping/analytics.html', ctx)
    months = defaultdict(lambda: {'plans': 0, 'planned': 0.0, 'budget': 0, 'ordered': 0, 'saved': 0})
    for p in request.user.plans.filter(status='ok'):
        key = p.created_at.strftime('%Y-%m')
        m = months[key]
        m['plans'] += 1
        m['planned'] += p.purchase or 0
        m['budget'] += p.budget
    for h in request.user.handoffs.filter(status='confirmed'):
        key = (h.confirmed_at or h.created_at).strftime('%Y-%m')
        months[key]['ordered'] += h.subtotal + h.delivery_fee
    rows = []
    for k in sorted(months):
        m = months[k]
        y, mo = k.split('-')
        rows.append({'key': k, 'label': f'{mo}/{y}', **m, 'left': m['budget'] - m['planned']})
    chart = None
    if rows:
        chart = {'type': 'col', 'h': 220, 'labels': [r['label'] for r in rows], 'values': [round(r['planned']) for r in rows], 'fmtY': 'k',
                 'label': 'Tiền đi chợ theo thực đơn mỗi tháng', 'tips': [[r['label'], fmt.vnd(r['planned']), f"{r['plans']} thực đơn"] for r in rows]}
    ctx.update({'rows': rows, 'chart': chart, 'total_planned': sum(r['planned'] for r in rows), 'total_ordered': sum(r['ordered'] for r in rows)})
    return render(request, 'shopping/analytics.html', ctx)


@staff_member_required
def commission(request):
    """Bảng hoa hồng ước tính cho đội vận hành (chỉ nhân viên)."""
    qs = CartHandoff.objects.select_related('supplier')
    rows = defaultdict(lambda: {'created': 0, 'confirmed': 0, 'gmv': 0, 'est': 0, 'est_confirmed': 0})
    for h in qs:
        r = rows[h.supplier.name]
        r['created'] += 1
        r['gmv'] += h.subtotal
        r['est'] += h.est_commission
        if h.status == 'confirmed':
            r['confirmed'] += 1
            r['est_confirmed'] += h.est_commission
    out = [{'name': k, **v} for k, v in sorted(rows.items())]
    return render(request, 'shopping/commission.html', {'rows': out, 'tot_est': sum(r['est'] for r in out), 'tot_conf': sum(r['est_confirmed'] for r in out), 'nav': 'shop'})
