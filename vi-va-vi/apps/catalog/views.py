"""Trang Quản lý giá cho nhân viên: tổng quan phủ giá, hàng chờ duyệt, chi tiết nguyên liệu, nguồn và cài đặt."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.ai import provider, services
from apps.ai.models import AIJob

from . import pricing
from .catalog import get_catalog, reset_cache
from .models import Ingredient, PriceQuote, PriceSettings, Supplier


FILTERS = [('all', 'Tất cả'), ('sample', 'Giá mẫu'), ('stale', 'Quá hạn'), ('missing', 'Thiếu giá'), ('pending', 'Có giá chờ duyệt')]


def _stats():
    return {'pending': PriceQuote.objects.filter(status='review').count()}


def _job_ctx(job):
    prog = job.params.get('progress') or [0, 0]
    quotes = job.result.get('quotes', [])
    return {'job': job, 'live': provider.is_live(), 'pct': int(prog[0] / prog[1] * 100) if prog[1] else 0, 'prog': prog,
            'n_ok': sum(1 for q in quotes if q['status'] == 'ok'), 'n_review': sum(1 for q in quotes if q['status'] != 'ok'),
            'mode': job.params.get('apply_mode', 'none')}


@staff_member_required
def home(request):
    snap = pricing.snapshot()
    show = request.GET.get('show', 'all')
    cat_id = request.GET.get('cat', '')
    rows = snap['rows']
    if show in ('stale', 'sample', 'missing', 'pending'):
        rows = [r for r in rows if show in r['flags']]
    if cat_id:
        rows = [r for r in rows if r['ing'].cat.code == cat_id]
    codes = [s.code for s in snap['sups'] if s.site]
    ps = snap['ps']
    jobs = AIJob.objects.filter(kind='price_refresh', params__admin=True)[:5]
    from .models import Category
    return render(request, 'pricing/home.html', {
        'nav': 'pricing', 'filters': FILTERS, **snap, 'rows': rows, 'show': show, 'cat_id': cat_id, 'cats': Category.objects.all(), 'live': provider.is_live(),
        'scopes': pricing.SCOPES, 'scope_counts': pricing.count_by_scope(codes), 'fetchable': [s for s in snap['sups'] if s.site],
        'max_items': ps.batch_limit // 2, 'jobs': jobs,
    })


@staff_member_required
@require_POST
def refresh(request):
    ps = PriceSettings.get()
    cat = get_catalog()
    scope = request.POST.get('scope') if request.POST.get('scope') in dict(pricing.SCOPES) else 'missing'
    sups = [s for s in request.POST.getlist('sup') if s in cat.sup]
    try:
        limit = max(1, min(int(request.POST.get('limit', 20)), ps.batch_limit // 2))
    except ValueError:
        limit = 20
    mode = request.POST.get('mode') if request.POST.get('mode') in ('auto', 'review', 'none') else 'review'
    pairs = pricing.refresh_pairs(scope, sups, limit)
    if not pairs:
        return render(request, 'ai/_notice.html', {'text': 'Không có mục nào cần làm mới theo lựa chọn này.'})
    job = services.start_job(request.user, 'price_refresh', {'pairs': pairs, 'budget_calls': ps.batch_limit, 'apply_mode': mode, 'admin': True},
                             lambda j: services.run_price_refresh(j, cat))
    return render(request, 'pricing/_job.html', _job_ctx(job))


@staff_member_required
def job_status(request, pk):
    return render(request, 'pricing/_job.html', _job_ctx(get_object_or_404(AIJob, pk=pk, kind='price_refresh')))


@staff_member_required
def queue(request):
    if request.method == 'POST':
        ids = [int(i) for i in request.POST.getlist('q') if i.isdigit()]
        act = request.POST.get('act')
        if ids and act in ('approve', 'reject'):
            n = pricing.review(ids, act, request.user)
            messages.success(request, f'Đã {"duyệt" if act == "approve" else "từ chối"} {n} báo giá.')
        else:
            messages.error(request, 'Chọn ít nhất một báo giá.')
        return redirect(request.POST.get('next') or 'pricing:queue')
    qs = PriceQuote.objects.filter(status='review').select_related('ingredient', 'supplier').order_by('-created_at')
    rows = []
    cat = get_catalog()
    for q in qs[:200]:
        cur = cat.ing.get(q.ingredient.code, {}).get('prices', {}).get(q.supplier.code)
        rows.append({'q': q, 'cur': cur, 'change': ((q.price / cur - 1) * 100) if cur else None, 'unit': 'cái' if q.ingredient.price_per == 1 else ('kg' if q.ingredient.unit == 'g' else 'lít')})
    return render(request, 'pricing/queue.html', {'nav': 'pricing', 'rows': rows, 'total': qs.count(), 'stats': _stats()})


@staff_member_required
def ingredient(request, code):
    ing = get_object_or_404(Ingredient.objects.select_related('cat'), code=code)
    sups = list(Supplier.objects.filter(active=True))
    if request.method == 'POST':
        act = request.POST.get('act')
        if act == 'manual':
            sup = Supplier.objects.filter(code=request.POST.get('sup')).first()
            try:
                price = float(str(request.POST.get('price', '')).replace('.', '').replace(',', '.'))
                on = date.fromisoformat(request.POST.get('on') or date.today().isoformat())
            except ValueError:
                price, on = 0, date.today()
            if not sup or price <= 0:
                messages.error(request, 'Chọn nơi bán và nhập giá lớn hơn 0.')
            else:
                pricing.add_manual(ing, sup, price, on, request.POST.get('url', ''), request.POST.get('note', ''), request.user)
                reset_cache()
                messages.success(request, f'Đã ghi giá {ing.name} ở {sup.name}.')
        elif act in ('approve', 'reject') and request.POST.get('q', '').isdigit():
            pricing.review([int(request.POST['q'])], act, request.user)
            messages.success(request, 'Đã cập nhật báo giá.')
        return redirect('pricing:ingredient', code=code)
    quotes = list(ing.quotes.select_related('supplier', 'reviewed_by').order_by('-observed_on', '-id')[:120])
    cur = {}
    for q in quotes:
        if q.status == 'ok':
            cur.setdefault(q.supplier_id, q)
    today = date.today()
    current = [{'sup': s, 'q': cur.get(s.id), 'age': (today - cur[s.id].observed_on).days if s.id in cur else None} for s in sups]
    return render(request, 'pricing/ingredient.html', {
        'nav': 'pricing', 'stats': _stats(), 'ing': ing, 'current': current, 'quotes': quotes, 'sups': sups, 'today': today,
        'unit': 'cái' if ing.price_per == 1 else ('kg' if ing.unit == 'g' else 'lít'), 'chart': pricing.history_chart(quotes, sups),
    })


@staff_member_required
def sources(request):
    ps = PriceSettings.get()
    if request.method == 'POST':
        act = request.POST.get('act')
        try:
            if act == 'settings':
                ps.min_ratio = max(0.05, min(1.0, float(request.POST.get('min_ratio', ps.min_ratio))))
                ps.max_ratio = max(1.0, min(20.0, float(request.POST.get('max_ratio', ps.max_ratio))))
                ps.stale_days = max(1, min(90, int(request.POST.get('stale_days', ps.stale_days))))
                ps.batch_limit = max(2, min(400, int(request.POST.get('batch_limit', ps.batch_limit))))
                ps.auto_apply = bool(request.POST.get('auto_apply'))
                if request.POST.get('search_engine') in dict(PriceSettings.ENGINES):
                    ps.search_engine = request.POST['search_engine']
                ps.save()
                messages.success(request, 'Đã lưu cài đặt lấy giá.')
            elif act == 'supplier':
                s = get_object_or_404(Supplier, pk=request.POST.get('id'))
                s.name = request.POST.get('name', s.name).strip()[:80] or s.name
                s.site = request.POST.get('site', '').strip().lower().removeprefix('https://').removeprefix('http://').removeprefix('www.').split('/')[0][:120]
                s.online = bool(request.POST.get('online'))
                s.active = bool(request.POST.get('active'))
                s.cart_url = request.POST.get('cart_url', '').strip()[:300]
                rate = Decimal(str(request.POST.get('commission', '0')).replace(',', '.')) / 100
                s.commission_rate = max(Decimal('0'), min(Decimal('0.3'), rate))
                s.save()
                reset_cache()
                messages.success(request, f'Đã lưu {s.name}.')
            elif act == 'new_supplier':
                name = request.POST.get('name', '').strip()[:80]
                site = request.POST.get('site', '').strip().lower().removeprefix('https://').removeprefix('http://').removeprefix('www.').split('/')[0][:120]
                if not name:
                    messages.error(request, 'Nhập tên nhà bán.')
                else:
                    n = Supplier.objects.count()
                    code = next((c for c in 'efghijklmnopqrstuvwxyz' if not Supplier.objects.filter(code=c).exists()), f's{n}')
                    Supplier.objects.create(code=code, name=name, site=site, online=bool(site), order=n)
                    reset_cache()
                    messages.success(request, f'Đã thêm nhà bán {name}. Chạy "Làm mới giá" để AI tìm giá ở đây.')
        except (ValueError, InvalidOperation):
            messages.error(request, 'Giá trị không hợp lệ.')
        return redirect('pricing:sources')
    from django.conf import settings
    order = provider.engine_order(ps.search_engine)
    return render(request, 'pricing/sources.html', {'nav': 'pricing', 'stats': _stats(), 'ps': ps, 'engines': PriceSettings.ENGINES,
                                                    'has_tavily': bool(settings.TAVILY_API_KEY), 'has_deepseek': bool(settings.DEEPSEEK_API_KEY),
                                                    'engine_order': ' → '.join({'tavily': 'Tavily', 'deepseek': 'DeepSeek'}[e] for e in order), 'suppliers': Supplier.objects.all(), 'live': provider.is_live(),
                                                    'rate_pct': {s.pk: float(s.commission_rate) * 100 for s in Supplier.objects.all()}})


# ---------------------------------------------------------------- Gói, giá gói, hạn mức, quy tắc kinh doanh
PLAN_NUM = [('price_vnd', 0, 10 ** 8), ('plans_per_month', 1, 100000), ('max_days', 1, 14), ('max_members', 1, 10), ('pantry_items', 1, 5000),
            ('ai_lookups_per_day', 0, 2000), ('ai_chat_per_day', 0, 2000)]
PLAN_BOOL = ['expiry_tracking', 'multi_store', 'monthly_analytics', 'advanced_personalization', 'ai_assistant']
BIZ_NUM = [('free_ship_from', 0, 10 ** 7), ('ship_fee', 0, 10 ** 6), ('premium_days', 1, 366), ('kitchen_trial_days', 0, 90), ('kitchen_days', 1, 366)]


def _to_int(v, lo, hi, default):
    try:
        n = int(float(str(v).replace('.', '').replace(',', '.').strip()))
    except ValueError:
        return default
    return max(lo, min(hi, n))


@staff_member_required
def plans(request):
    from django.db import transaction

    from apps.accounts import tiers
    from apps.accounts.models import BusinessSettings, KitchenTier, PlanConfig

    if request.method == 'POST':
        act = request.POST.get('act')
        if act == 'plan':
            cfg = get_object_or_404(PlanConfig, key=request.POST.get('key'))
            cfg.label = (request.POST.get('label') or cfg.label).strip()[:40]
            for f, lo, hi in PLAN_NUM:
                setattr(cfg, f, _to_int(request.POST.get(f), lo, hi, getattr(cfg, f)))
            for f in PLAN_BOOL:
                setattr(cfg, f, bool(request.POST.get(f)))
            cfg.save()
            messages.success(request, f'Đã lưu gói {cfg.label}. Có hiệu lực ngay.')
        elif act == 'kitchen':
            rows = list(KitchenTier.objects.order_by('max_portions'))
            new = [(r, _to_int(request.POST.get(f'max_{r.key}'), tiers.KITCHEN_MIN_PORTIONS + 1, tiers.KITCHEN_MAX_PORTIONS, r.max_portions),
                    _to_int(request.POST.get(f'price_{r.key}'), 0, 10 ** 9, r.price_vnd)) for r in rows]
            caps = [n[1] for n in new]
            if caps != sorted(set(caps)) or caps[-1] != tiers.KITCHEN_MAX_PORTIONS:
                messages.error(request, f'Số suất tối đa phải tăng dần và gói cuối phải là {tiers.KITCHEN_MAX_PORTIONS} suất.')
            else:
                with transaction.atomic():
                    for r, mx, price in new:
                        r.max_portions, r.price_vnd = mx, price
                        r.save()
                messages.success(request, 'Đã lưu các gói bếp ăn.')
        elif act == 'business':
            b = BusinessSettings.objects.first() or BusinessSettings()
            for f, lo, hi in BIZ_NUM:
                setattr(b, f, _to_int(request.POST.get(f), lo, hi, getattr(b, f)))
            b.save()
            messages.success(request, 'Đã lưu quy tắc kinh doanh.')
        tiers.clear_cache()
        return redirect('pricing:plans')

    def fields(cfg):
        return [{'f': f, 'label': cfg._meta.get_field(f).verbose_name, 'value': getattr(cfg, f)} for f, _lo, _hi in PLAN_NUM]

    cfgs = list(PlanConfig.objects.all())
    biz = BusinessSettings.objects.first() or BusinessSettings()
    kitchen = list(KitchenTier.objects.order_by('max_portions'))
    prev = tiers.KITCHEN_MIN_PORTIONS
    for k in kitchen:
        k.min_portions, prev = prev, k.max_portions
    return render(request, 'pricing/plans.html', {
        'nav': 'pricing', 'stats': _stats(),
        'plans': [{'cfg': c, 'nums': fields(c), 'bools': [{'f': f, 'label': c._meta.get_field(f).verbose_name, 'value': getattr(c, f)} for f in PLAN_BOOL]} for c in cfgs],
        'kitchen': kitchen, 'biz': [{'f': f, 'label': biz._meta.get_field(f).verbose_name, 'value': getattr(biz, f)} for f, _lo, _hi in BIZ_NUM],
    })
