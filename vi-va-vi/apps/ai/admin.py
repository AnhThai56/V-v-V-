from django.contrib import admin

from .models import MissingIngredient


@admin.register(MissingIngredient)
class MissingIngredientAdmin(admin.ModelAdmin):
    list_display = ('name', 'hits', 'last_query', 'last_seen')
    search_fields = ('name', 'last_query')
    ordering = ('-hits', '-last_seen')
    readonly_fields = ('first_seen', 'last_seen')
