import hashlib

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from . import usage
from .forms import SignupForm
from .models import MockPayment
from .tiers import COMPARE_ROWS, TIERS, business, premium_price

User = get_user_model()

# Tài khoản dùng thử một chạm (chỉ khi DEMO_MODE bật). Tạo bằng `manage.py seed_demo`.
DEMO_ACCOUNTS = {
    'free': ('demo_free', 'Dùng thử gói Miễn phí'),
    'premium': ('demo_premium', 'Dùng thử gói Premium'),
    'bep': ('demo_bep', 'Dùng thử Bếp ăn doanh nghiệp'),
    'admin': ('demo_admin', 'Dùng thử Quản trị giá (nhân viên)'),
}


RESET_MAILS_PER_HOUR = 3


class PasswordResetStart(auth_views.PasswordResetView):
    """Quên mật khẩu: gửi liên kết đặt lại (hiệu lực 2 giờ) tới email đã đăng ký.

    Luôn trả trang "đã gửi" dù email có tài khoản hay không, để không lộ email nào đã đăng ký. Mỗi email nhận tối đa
    RESET_MAILS_PER_HOUR thư mỗi giờ để không bị dùng làm công cụ làm ngập hộp thư người khác (bộ đếm nằm trong bộ nhớ
    từng tiến trình, nên chạy nhiều tiến trình thì giới hạn thực tế cao hơn một chút)."""
    template_name = 'accounts/password_reset.html'
    email_template_name = 'accounts/email/password_reset.txt'
    subject_template_name = 'accounts/email/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')

    def form_valid(self, form):
        key = 'pwreset:' + hashlib.sha256(form.cleaned_data['email'].strip().lower().encode()).hexdigest()
        cache.add(key, 0, 3600)
        try:
            count = cache.incr(key)
        except ValueError:                 # bộ đếm vừa hết hạn giữa hai lệnh
            cache.set(key, 1, 3600)
            count = 1
        if count > RESET_MAILS_PER_HOUR:
            return HttpResponseRedirect(self.get_success_url())
        return super().form_valid(form)


def signup(request):
    if request.user.is_authenticated:
        return redirect('planner:home')
    form = SignupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Đã tạo tài khoản. Bạn đang dùng gói Miễn phí.')
        return redirect('planner:home')
    return render(request, 'accounts/signup.html', {'form': form})


@require_POST
def demo_login(request, role):
    if not settings.DEMO_MODE or role not in DEMO_ACCOUNTS:
        raise Http404
    try:
        user = User.objects.get(username=DEMO_ACCOUNTS[role][0])
    except User.DoesNotExist:
        messages.error(request, 'Chưa có tài khoản demo. Chạy: python manage.py seed_demo')
        return redirect('accounts:login')
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    return redirect({'bep': 'kitchens:home', 'admin': 'pricing:home'}.get(role, 'planner:home'))


@login_required
def account(request):
    profile = usage.profile_of(request.user)
    meters = [
        ('Thực đơn đã lập tháng này', usage.quota(request.user, 'plan')),
        ('Lượt AI tìm giá và công thức hôm nay', usage.quota(request.user, 'ai_lookup')),
        ('Lượt hỏi trợ lý AI hôm nay', usage.quota(request.user, 'ai_chat')),
    ]
    return render(request, 'accounts/account.html', {
        'profile': profile, 'meters': meters, 'limits': profile.limits,
        'payments': request.user.mock_payments.all()[:10],
    })


@login_required
def upgrade(request):
    profile = usage.profile_of(request.user)
    if request.method == 'POST':
        if request.POST.get('action') == 'cancel':
            profile.cancel_premium()
            messages.info(request, 'Đã hủy Premium. Bạn quay về gói Miễn phí.')
        else:
            days = business()['premium_days']
            MockPayment.objects.create(user=request.user, product='premium', amount_vnd=premium_price())
            profile.grant_premium(days)
            messages.success(request, f'Đã nâng cấp Premium {days} ngày (thanh toán mô phỏng, chưa trừ tiền thật).')
        return redirect('accounts:account')
    return render(request, 'accounts/upgrade.html', {
        'profile': profile, 'rows': COMPARE_ROWS, 'free': TIERS['free'], 'premium': TIERS['premium'],
        'price': premium_price(), 'days': business()['premium_days'],
    })
