from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = 'accounts'

urlpatterns = [
    path('dang-nhap/', auth_views.LoginView.as_view(
        template_name='accounts/login.html', redirect_authenticated_user=True,
        extra_context={'demo_roles': [(role, label) for role, (_u, label) in views.DEMO_ACCOUNTS.items()]},
    ), name='login'),
    path('dang-xuat/', auth_views.LogoutView.as_view(), name='logout'),
    path('dang-ky/', views.signup, name='signup'),
    path('quen-mat-khau/', views.PasswordResetStart.as_view(), name='password_reset'),
    path('quen-mat-khau/da-gui/', auth_views.PasswordResetDoneView.as_view(template_name='accounts/password_reset_done.html'), name='password_reset_done'),
    path('dat-lai-mat-khau/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='accounts/password_reset_confirm.html', success_url=reverse_lazy('accounts:password_reset_complete')), name='password_reset_confirm'),
    path('dat-lai-mat-khau/xong/', auth_views.PasswordResetCompleteView.as_view(template_name='accounts/password_reset_complete.html'), name='password_reset_complete'),
    path('dung-thu/<str:role>/', views.demo_login, name='demo'),
    path('tai-khoan/', views.account, name='account'),
    path('nang-cap/', views.upgrade, name='upgrade'),
]
