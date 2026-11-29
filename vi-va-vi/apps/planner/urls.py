from django.urls import path

from . import views

app_name = 'planner'

urlpatterns = [
    path('lap-thuc-don/', views.home, name='home'),
    path('lap-thuc-don/chay/', views.run, name='run'),
    path('lap-thuc-don/thanh-vien/', views.member_card, name='member'),
    path('lap-thuc-don/<int:pk>/', views.plan_detail, name='plan'),
    path('lap-thuc-don/<int:pk>/ket-qua/', views.plan_partial, name='partial'),
    path('lap-thuc-don/<int:pk>/doi-mon/', views.swap, name='swap'),
    path('lap-thuc-don/<int:pk>/chon-mon/', views.pick, name='pick'),
    path('lap-thuc-don/<int:pk>/phuong-an-khac/', views.reseed, name='reseed'),
    path('lap-thuc-don/<int:pk>/tang-ngan-sach/', views.rerun_budget, name='budget'),
    path('lap-thuc-don/<int:pk>/da-mua/', views.shop_toggle, name='shop_toggle'),
    path('mon/<str:code>/', views.dish_dialog, name='dish'),
    path('thi-truong/', views.market, name='market'),
]
