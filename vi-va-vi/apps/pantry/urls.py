from django.urls import path

from . import views

app_name = 'pantry'

urlpatterns = [
    path('tu-lanh/', views.home, name='home'),
    path('tu-lanh/nhanh/', views.quick, name='quick'),
    path('tu-lanh/them/', views.add, name='add'),
    path('tu-lanh/<int:pk>/sua/', views.update, name='update'),
    path('tu-lanh/<int:pk>/xoa/', views.delete, name='delete'),
    path('tu-lanh/mau/', views.sample, name='sample'),
]
