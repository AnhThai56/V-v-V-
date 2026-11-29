from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts import usage
from apps.catalog.catalog import get_catalog
from apps.catalog.models import Dish, PriceSettings
from apps.planner import services as plan_services
from apps.shopping import optimizer
from apps.planner import views as plan_views
from apps.planner.models import PlanRecord

from . import provider, services
from .models import AIJob, ChatTurn, UserSource


def _can_approve(user):
    return user.is_staff or settings.DEMO_MODE


def _job_ctx(request, job):
    saved = job.params.get('saved', {})
    cat = get_catalog()
    recipes = [{**r, 'i': i, 'saved': saved.get(str(i)), 'names': [cat.ing[c]['name'] for c, _q in r.get('items', []) if c in cat.ing]}
               for i, r in enumerate(job.result.get('recipes', []))]
    return {'job': job, 'live': provider.is_live(), 'can_approve': _can_approve(request.user), 'applied': bool(job.params.get('applied')), 'recipes': recipes}


@login_required
def home(request):
    cat = get_catalog()
    profile = usage.profile_of(request.user)
    latest = request.user.plans.filter(status='ok').first()
    default_ings = []
    if latest:
        rep = plan_services.report_for(latest)
        rows = sorted([r for r in rep['ev']['shop'] if r['buy'] > 0], key=lambda r: -r['cost']) if rep.get('ev') else []
        default_ings = [r['id'] for r in rows[:8]]
    pending = Dish.objects.filter(status='pending').select_related('imported_by')
    if not request.user.is_staff:
        pending = pending.filter(imported_by=request.user)
    return render(request, 'ai/home.html', {
        'nav': 'ai', 'live': provider.is_live(), 'cat': cat, 'ings': list(cat.ing.values()), 'default_ings': default_ings,
        'suppliers': [s for s in cat.suppliers if s['site']], 'sources': request.user.sources.all(),
        'jobs': request.user.ai_jobs.all()[:5], 'pending': pending[:10], 'turns': list(request.user.ai_turns.all().order_by('-created_at')[:12])[::-1],
        'lookup_quota': usage.quota(request.user, 'ai_lookup'), 'chat_quota': usage.quota(request.user, 'ai_chat'),
        'limits': profile.limits, 'is_premium': profile.is_premium, 'can_approve': _can_approve(request.user),
    })


def _quota_block(request):
    q = usage.quota(request.user, 'ai_lookup')
    if q.ok:
        return None
    return render(request, 'ai/_notice.html', {'text': q.message, 'upgrade': not usage.profile_of(request.user).is_premium})


@login_required
@require_POST
def price_start(request):
    blocked = _quota_block(request)
    if blocked:
        return blocked
    cat = get_catalog()
    ings = [c for c in request.POST.getlist('ing') if c in cat.ing][:10]
    sups = [s for s in request.POST.getlist('sup') if s in cat.sup]
    if not ings or not sups:
        return render(request, 'ai/_notice.html', {'text': 'Chọn ít nhất 1 nguyên liệu và 1 nơi bán.'})
    domains = services.user_domains(request.user, 'price')
    job = services.start_job(request.user, 'price_refresh', {'ingredients': ings, 'suppliers': sups, 'domains': domains}, lambda j: services.run_price_refresh(j, cat))
    usage.record(request.user, 'ai_lookup')
    return render(request, 'ai/_job.html', _job_ctx(request, job))


@login_required
@require_POST
def price_plan(request, pk):
    """Tìm giá trên web cho các món đắt nhất trong danh sách đi chợ của một thực đơn, ở 2 nơi bán online rẻ nhất."""
    blocked = _quota_block(request)
    if blocked:
        return blocked
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    cat = get_catalog()
    rep = plan_services.report_for(record)
    if not rep.get('ev'):
        return render(request, 'ai/_notice.html', {'text': 'Thực đơn này chưa có danh sách đi chợ.'})
    shop = rep['ev']['shop']
    items = sorted([r for r in shop if r['buy'] > 0], key=lambda r: -r['cost'])[:8]
    online = sorted([r for r in optimizer.supplier_rows(cat, rep['ctx'].pr, shop) if r['online'] and r['site']], key=lambda r: r['total'])[:2]
    pairs = [[r['id'], s['id']] for r in items for s in online]
    if not pairs:
        return render(request, 'ai/_notice.html', {'text': 'Không có món nào cần mua hoặc không có nơi bán nào có website.'})
    budget = min(PriceSettings.get().batch_limit, len(pairs) * 3)
    job = services.start_job(request.user, 'price_refresh', {'pairs': pairs, 'budget_calls': budget, 'apply_mode': 'none', 'plan': pk},
                             lambda j: services.run_price_refresh(j, cat))
    usage.record(request.user, 'ai_lookup')
    return render(request, 'ai/_job.html', _job_ctx(request, job))


@login_required
@require_POST
def compare_plan(request, pk):
    """So sánh sản phẩm ở nhiều nơi bán cho các món đắt nhất trong danh sách đi chợ: AI đọc và lọc đúng loại hàng, code chọn rẻ nhất."""
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    res = services.start_plan_compare(request.user, record, request.POST.getlist('sup'), request.POST.get('own') == '1', request.POST.get('n'))
    if 'job' not in res:
        return render(request, 'ai/_notice.html', {'text': res['notice'], 'upgrade': res.get('upgrade', False)})
    return render(request, 'ai/_job.html', _job_ctx(request, res['job']))


@login_required
@require_POST
def recipe_start(request):
    blocked = _quota_block(request)
    if blocked:
        return blocked
    query = request.POST.get('query', '').strip()
    if not query:
        return render(request, 'ai/_notice.html', {'text': 'Nhập tên món cần tìm, ví dụ: canh chua cá.'})
    cat = get_catalog()
    user = request.user
    job = services.start_job(user, 'recipe_import', {'query': query[:120]}, lambda j: services.run_recipe_import(j, cat, user))
    usage.record(request.user, 'ai_lookup')
    return render(request, 'ai/_job.html', _job_ctx(request, job))


@login_required
def job_status(request, pk):
    job = get_object_or_404(AIJob, pk=pk, user=request.user)
    return render(request, 'ai/_job.html', _job_ctx(request, job))


@login_required
@require_POST
def job_apply(request, pk):
    job = get_object_or_404(AIJob, pk=pk, user=request.user, kind__in=('price_refresh', 'price_compare'), status='done')
    if job.params.get('applied'):
        return render(request, 'ai/_job.html', _job_ctx(request, job))
    made, direct = services.apply_price_job(job, request.user, get_catalog())
    job.params = {**job.params, 'applied': True, 'applied_direct': direct, 'applied_count': made}
    job.save(update_fields=['params'])
    return render(request, 'ai/_job.html', _job_ctx(request, job))


@login_required
@require_POST
def recipe_save(request, pk):
    job = get_object_or_404(AIJob, pk=pk, user=request.user, kind='recipe_import', status='done')
    try:
        rec = job.result['recipes'][int(request.POST.get('idx', '-1'))]
    except (ValueError, IndexError, KeyError):
        raise Http404
    dish = services.save_recipe(request.user, rec)
    saved = dict(job.params.get('saved', {}))
    if dish:
        saved[str(request.POST.get('idx'))] = dish.name
        job.params = {**job.params, 'saved': saved}
        job.save(update_fields=['params'])
    return render(request, 'ai/_job.html', _job_ctx(request, job))


@login_required
@require_POST
def dish_review(request, pk):
    if not _can_approve(request.user):
        raise Http404
    dish = get_object_or_404(Dish, pk=pk, status='pending')
    dish.status = 'approved' if request.POST.get('act') == 'approve' else 'rejected'
    dish.save(update_fields=['status'])
    messages.success(request, f'Đã {"duyệt" if dish.status == "approved" else "từ chối"} món "{dish.name}".')
    return redirect('ai:home')


@login_required
@require_POST
def source_add(request):
    d = services.clean_domain(request.POST.get('domain'))
    kind = request.POST.get('kind') if request.POST.get('kind') in ('price', 'recipe') else 'price'
    if not d:
        messages.error(request, 'Tên miền không hợp lệ. Ví dụ: cooponline.vn')
    elif request.user.sources.count() >= 10:
        messages.error(request, 'Tối đa 10 nguồn riêng.')
    else:
        UserSource.objects.get_or_create(user=request.user, domain=d, kind=kind, defaults={'label': request.POST.get('label', '')[:80]})
        messages.success(request, f'Đã thêm nguồn {d}.')
    return redirect('ai:home')


@login_required
@require_POST
def source_del(request, pk):
    get_object_or_404(UserSource, pk=pk, user=request.user).delete()
    return redirect('ai:home')


@login_required
@require_POST
def chat_send(request):
    cat = get_catalog()
    services.chat(request.user, request.POST.get('text', ''), cat)
    turns = list(request.user.ai_turns.all().order_by('-created_at')[:12])[::-1]
    return render(request, 'ai/_chat.html', {'turns': turns, 'chat_quota': usage.quota(request.user, 'ai_chat'), 'live': provider.is_live()})


@login_required
def explain(request, pk):
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    ctx = plan_views._results_context(request, record)
    vm = ctx['vm']
    lines, used_ai = services.explain(request.user, vm, ctx['cat'])
    return render(request, 'ai/_explain.html', {'lines': lines, 'used_ai': used_ai, 'live': provider.is_live(), 'vm': vm})
