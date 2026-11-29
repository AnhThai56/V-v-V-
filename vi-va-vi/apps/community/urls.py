from django.urls import path

from . import views

app_name = 'community'

urlpatterns = [
    path('cong-dong/', views.home, name='home'),
    path('cong-dong/dang/', views.post, name='post'),
    path('cong-dong/tro-chuyen/', views.chat, name='chat'),
]
