from django.urls import path

from . import views

app_name = 'kitchens'

urlpatterns = [
    path('bep-an/', views.home, name='home'),
    path('bep-an/tao/', views.create, name='create'),
    path('bep-an/<int:pk>/', views.detail, name='detail'),
    path('bep-an/<int:pk>/lap-thuc-don/', views.plan, name='plan'),
    path('bep-an/<int:pk>/dang-ky/', views.subscribe, name='subscribe'),
    path('bep-an/<int:pk>/duyet/', views.sign, name='sign'),
    path('bep-an/<int:pk>/don-nhap/<int:plan_id>.csv', views.export_csv, name='csv'),
]
