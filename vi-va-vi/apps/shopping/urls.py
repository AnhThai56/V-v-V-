from django.urls import path

from . import views

app_name = 'shopping'

urlpatterns = [
    path('di-cho/', views.home, name='home'),
    path('di-cho/dat-mua/<int:pk>/', views.order, name='order'),
    path('di-cho/gio/<str:ref>/', views.cart, name='cart'),
    path('di-cho/gio/<str:ref>/thao-tac/', views.cart_action, name='cart_action'),
    path('chi-tieu/', views.analytics, name='analytics'),
    path('van-hanh/hoa-hong/', views.commission, name='commission'),
]
