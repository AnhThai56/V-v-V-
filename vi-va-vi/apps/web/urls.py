from django.urls import path

from . import views

app_name = 'web'

urlpatterns = [
    path('healthz/', views.healthz, name='healthz'),
    path('', views.landing, name='landing'),
    path('bang-gia/', views.pricing, name='pricing'),
    path('du-lieu/', views.method, name='method'),
]
