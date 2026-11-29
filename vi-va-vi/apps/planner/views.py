from datetime import date

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts import usage
from apps.accounts.tiers import TIERS
from apps.ai import provider as ai_provider, services as ai_services
from apps.catalog.catalog import get_catalog
from apps.web import fmt

from . import inputs, services, viewmodel
from .engine import GOALS, bmi, bmi_class
from .models import PlanRecord


def _form_context(request, inp, cat):
    profile = usage.profile_of(request.user)
    return {
        'nav': 'plan', 'inp': inp, 'allergens': cat.allergens, 'regions': cat.regions, 'activities': cat.activity,
        'presets': inputs.PRESETS, 'goals': inputs.GOAL, 'styles': inputs.STYLE, 'sexes': inputs.SEX,
        'dish_groups': [(g, label, [d for d in cat.dishes if d['grp'] == g]) for g, label in cat.groups.items() if g in ('man', 'rau', 'tb', 'sang')],
        'limits': profile.limits, 'is_premium': profile.is_premium, 'premium_limits': TIERS['premium'],
        'pantry': list(request.user.pantry.select_related('ingredient')[:12]),
        'pantry_count': request.user.pantry.count(),
        'quota': usage.quota(request.user, 'plan'),
        'ai_quota': usage.quota(request.user, 'ai_lookup'),
        # AI tự so giá sau khi lập thực đơn: nơi bán có website để chọn, giới hạn theo gói, và có khóa AI thật hay chỉ chế độ mẫu
        'ai_suppliers': [s for s in cat.suppliers if s['site']], 'ai_live': ai_provider.is_live(),
        'ai_max_items': ai_services.COMPARE_LIMITS['premium' if profile.is_premium else 'free'][0],
        'ai_max_provs': ai_services.COMPARE_LIMITS['premium' if profile.is_premium else 'free'][1],
    }


def _fit_to_plan(inp, limits):
    """Điền sẵn form theo hạn mức gói: kịch bản mẫu hay lần nhập cũ có thể nhiều thành viên hơn gói cho phép (Miễn phí chỉ 1 người), nếu để nguyên
    thì lần lập đầu bị chặn ngay. Giữ các thành viên đầu tiên và báo rõ. Trả (inp, ghi chú để hiện ở thanh bên)."""
    n = limits['max_members']
    members = inp.get('members') or []
    if len(members) <= n:
        return inp, ''
    kept, dropped = members[:n], members[n:]
    inp['members'] = kept
    q = lambda ms: ', '.join(f'"{m.get("name") or "thành viên"}"' for m in ms)  # noqa: E731
    return inputs.sync(inp), f'Gói {limits["label"]} quản lý {n} thành viên nên chỉ điền sẵn {q(kept)} (đã bỏ {q(dropped)}). Nhiều người hơn cần Premium.'


def _results_context(request, record):
    cat = get_catalog()
    profile = usage.profile_of(request.user)
    rep = services.report_for(record)
    vm = viewmodel.build(record, rep, cat, profile.limits, profile.is_premium)
    # Kết quả so sánh sản phẩm mới nhất của thực đơn này (nút bấm hoặc AI tự chạy), giữ nguyên khi tải lại trang
    job = request.user.ai_jobs.filter(kind='price_compare', params__plan=record.pk).first()
    if job is not None and job.status in ('queued', 'running'):
        ai_services.fail_stale_jobs()                       # việc bị bỏ dở do máy chủ khởi động lại thì không quay mãi
        job.refresh_from_db()
    # Thực đơn này chưa so giá nhưng người dùng từng so giá cho phương án khác (bấm "Phương án khác" tạo thực đơn mới): nhắc để khỏi tưởng kết quả bị mất
    prev = None if job is not None else request.user.ai_jobs.filter(kind='price_compare', status='done').first()
    return {'vm': vm, 'limits': profile.limits, 'is_premium': profile.is_premium, 'cat': cat, 'compare_job': job, 'compare_prev': prev,
            'can_approve': request.user.is_staff or settings.DEMO_MODE}


def _render_results(request, record, template='planner/_results.html', extra=None):
    return render(request, template, {**_results_context(request, record), **(extra or {})})


@login_required
def home(request):
    cat = get_catalog()
    today = date.today()
    profile = usage.profile_of(request.user)
    preset = request.GET.get('preset')
    if preset in inputs.PRESET_BY_ID:
        inp = inputs.preset_input(preset, today)
        latest = None
    else:
        inp = profile.saved_input or inputs.preset_input('gd', today)
        inp = inputs.sync(inp) if inp.get('members') else inputs.preset_input('gd', today)
        inp['start'] = max(inp.get('start') or '', (today.isoformat()))
        latest = request.user.plans.first()
    inp, member_note = _fit_to_plan(inp, profile.limits)
    ctx = _form_context(request, inp, cat)
    ctx['preset_id'] = preset or ''
    ctx['member_note'] = member_note
    ctx['record'] = latest
    if latest:
        ctx.update(_results_context(request, latest))
    return render(request, 'planner/home.html', ctx)


@login_required
def plan_detail(request, pk):
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    cat = get_catalog()
    ctx = _form_context(request, record.input, cat)
    ctx['record'] = record
    ctx.update(_results_context(request, record))
    return render(request, 'planner/home.html', ctx)


@login_required
@require_POST
def run(request):
    cat = get_catalog()
    today = date.today()
    profile = usage.profile_of(request.user)
    raw = inputs.parse_form(request.POST)
    inp, hits = inputs.normalize(raw, cat, profile.limits, today)
    if hits:
        return render(request, 'planner/_gate.html', {'hits': hits, 'limits': profile.limits, 'is_premium': profile.is_premium})
    q = usage.quota(request.user, 'plan')
    if not q.ok:
        return render(request, 'planner/_gate.html', {'hits': [{'text': q.message}], 'limits': profile.limits, 'is_premium': profile.is_premium})
    seed = 1
    record, _rep = services.run_and_save(request.user, inp, seed, title=request.POST.get('title', ''))
    usage.record(request.user, 'plan')
    profile.saved_input = inp
    profile.save(update_fields=['saved_input'])
    # Thực đơn do thuật toán lập (an toàn về dị ứng và dinh dưỡng). Ngay sau đó AI tự chạy nền: tìm sản phẩm ở các nơi bán người dùng chọn
    # ở thanh bên, lọc đúng loại hàng và chọn rẻ nhất; kết quả hiện ở tab Đi chợ khi xong.
    extra = {}
    if request.POST.get('ai_auto') and (_rep or {}).get('ev'):
        res = ai_services.start_plan_compare(request.user, record, request.POST.getlist('ai_sup'), bool(request.POST.get('ai_own')), request.POST.get('ai_n'))
        extra = {'auto_started': True} if 'job' in res else {'auto_note': res['notice']}
    if request.headers.get('X-Requested-With') != 'fetch':
        return redirect('planner:plan', pk=record.pk)
    return _render_results(request, record, extra=extra)


@login_required
def plan_partial(request, pk):
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    return _render_results(request, record)


def _ints(request, *names):
    try:
        return [int(request.POST[n]) for n in names]
    except (KeyError, ValueError):
        raise Http404


@login_required
@require_POST
def swap(request, pk):
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    di, mi, ii = _ints(request, 'di', 'mi', 'ii')
    services.swap(record, di, mi, ii)
    return _render_results(request, record)


@login_required
def pick(request, pk):
    """GET: hộp thoại danh sách món được chọn. POST: áp dụng món đã chọn."""
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    if request.method == 'POST':
        di, mi, ii = _ints(request, 'di', 'mi', 'ii')
        services.set_dish(record, di, mi, ii, request.POST.get('dish', ''))
        return _render_results(request, record)
    try:
        di, mi, ii = int(request.GET['di']), int(request.GET['mi']), int(request.GET['ii'])
    except (KeyError, ValueError):
        raise Http404
    it, cands = services.candidates(record, di, mi, ii)
    if it is None:
        raise Http404
    cat = get_catalog()
    return render(request, 'planner/_picker.html', {'rec': record, 'di': di, 'mi': mi, 'ii': ii, 'role_label': viewmodel.ROLE[it['role']],
                                                     'cands': cands, 'cat': cat})


@login_required
@require_POST
def reseed(request, pk):
    """Phương án khác với cùng điều kiện: tăng hạt giống, tạo thực đơn mới."""
    old = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    q = usage.quota(request.user, 'plan')
    if not q.ok:
        profile = usage.profile_of(request.user)
        return render(request, 'planner/_gate.html', {'hits': [{'text': q.message}], 'limits': profile.limits, 'is_premium': profile.is_premium})
    record, _ = services.run_and_save(request.user, old.input, old.seed + 1, title=old.title, fridge=old.fridge, today=old.today)
    usage.record(request.user, 'plan')
    return _render_results(request, record)


@login_required
@require_POST
def rerun_budget(request, pk):
    """Nút gợi ý "Tăng ngân sách lên X và lập lại"."""
    old = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    cat = get_catalog()
    profile = usage.profile_of(request.user)
    raw = dict(old.input)
    raw['budget'] = request.POST.get('budget', old.input['budget'])
    inp, hits = inputs.normalize(raw, cat, profile.limits, date.today())
    record, _ = services.run_and_save(request.user, inp, 1, title=old.title)
    usage.record(request.user, 'plan')
    profile.saved_input = inp
    profile.save(update_fields=['saved_input'])
    return _render_results(request, record)


@login_required
@require_POST
def shop_toggle(request, pk):
    record = get_object_or_404(PlanRecord, pk=pk, user=request.user)
    ing = request.POST.get('ing', '')
    done = dict(record.shop_done or {})
    done[ing] = not done.get(ing)
    record.shop_done = done
    record.save(update_fields=['shop_done'])
    return HttpResponse(status=204)


@login_required
def member_card(request):
    try:
        idx = max(0, min(50, int(request.GET.get('i', 0))))
    except ValueError:
        idx = 0
    cat = get_catalog()
    m = inputs.new_member(idx)
    return render(request, 'planner/_member.html', {'m': m, 'idx': idx, 'activities': cat.activity, 'goals': inputs.GOAL, 'sexes': inputs.SEX, 'open': True})


@login_required
def dish_dialog(request, code):
    cat = get_catalog()
    dish = cat.dish.get(code)
    if not dish:
        raise Http404
    eng = services.engine()
    n = eng.dish_n(dish)
    rows = []
    pr = eng.pricer({'region': 'hcm', 'useMarket': False})
    cost = 0
    for iid, q in dish['items']:
        ing = cat.ing[iid]
        c = q * pr.unit(iid)
        cost += c
        rows.append({'name': ing['name'], 'qty': fmt.qty(ing, q), 'cost': c, 'id': iid})
    return render(request, 'planner/_dish.html', {'d': dish, 'n': n, 'rows': rows, 'cost': cost,
                                                   'role': viewmodel.ROLE.get(dish['grp'], ''), 'source': dish.get('source_url', '')})


@login_required
def market(request):
    from .market import build_market
    cat = get_catalog()
    profile = usage.profile_of(request.user)
    use_market = request.GET.get('market', '1') != '0'
    return render(request, 'planner/market.html', {'nav': 'market', **build_market(cat, services.engine(), use_market, profile.limits)})
