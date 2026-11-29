from django.urls import path

from . import views

app_name = 'ai'

urlpatterns = [
    path('tro-ly-ai/', views.home, name='home'),
    path('tro-ly-ai/tim-gia/', views.price_start, name='price'),
    path('tro-ly-ai/tim-gia/thuc-don/<int:pk>/', views.price_plan, name='price_plan'),
    path('tro-ly-ai/so-sanh/thuc-don/<int:pk>/', views.compare_plan, name='compare_plan'),
    path('tro-ly-ai/tim-cong-thuc/', views.recipe_start, name='recipe'),
    path('tro-ly-ai/viec/<int:pk>/', views.job_status, name='job'),
    path('tro-ly-ai/viec/<int:pk>/ap-dung/', views.job_apply, name='apply'),
    path('tro-ly-ai/viec/<int:pk>/luu-mon/', views.recipe_save, name='save_recipe'),
    path('tro-ly-ai/duyet-mon/<int:pk>/', views.dish_review, name='review'),
    path('tro-ly-ai/nguon/them/', views.source_add, name='source_add'),
    path('tro-ly-ai/nguon/<int:pk>/xoa/', views.source_del, name='source_del'),
    path('tro-ly-ai/hoi/', views.chat_send, name='chat'),
    path('tro-ly-ai/giai-thich/<int:pk>/', views.explain, name='explain'),
]
