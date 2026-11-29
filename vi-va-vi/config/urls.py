from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'Vị và Ví · Quản trị'
admin.site.site_title = 'Vị và Ví'

urlpatterns = [
    path('quan-tri/', admin.site.urls),
    path('', include('apps.web.urls')),
    path('', include('apps.accounts.urls')),
    path('', include('apps.planner.urls')),
    path('', include('apps.pantry.urls')),
    path('', include('apps.shopping.urls')),
    path('', include('apps.kitchens.urls')),
    path('', include('apps.community.urls')),
    path('', include('apps.ai.urls')),
    path('', include('apps.catalog.urls')),
]
