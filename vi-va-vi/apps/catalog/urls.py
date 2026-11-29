from django.urls import path

from . import views

app_name = 'pricing'

urlpatterns = [
    path('quan-ly-gia/', views.home, name='home'),
    path('quan-ly-gia/lam-moi/', views.refresh, name='refresh'),
    path('quan-ly-gia/viec/<int:pk>/', views.job_status, name='job'),
    path('quan-ly-gia/cho-duyet/', views.queue, name='queue'),
    path('quan-ly-gia/nguyen-lieu/<str:code>/', views.ingredient, name='ingredient'),
    path('quan-ly-gia/nguon/', views.sources, name='sources'),
    path('quan-ly-gia/goi/', views.plans, name='plans'),
]
