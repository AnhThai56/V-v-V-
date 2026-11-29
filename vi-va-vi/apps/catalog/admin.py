from django.contrib import admin, messages

from .catalog import reset_cache
from .models import (Allergen, Category, Dish, DishItem, Ingredient, MarketNews, PriceQuote, PriceSettings, Region, StorageClass, Supplier)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'site', 'online', 'commission_rate', 'active', 'order')
    list_editable = ('commission_rate', 'active', 'order')


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'cat', 'unit', 'base_price', 'kcal', 'hidden')
    list_filter = ('cat', 'kind', 'hidden')
    search_fields = ('name', 'code')


class DishItemInline(admin.TabularInline):
    model = DishItem
    extra = 0


@admin.register(Dish)
class DishAdmin(admin.ModelAdmin):
    list_display = ('name', 'grp', 'src', 'status', 'source_url')
    list_filter = ('grp', 'status')
    search_fields = ('name', 'code')
    inlines = [DishItemInline]
    actions = ['approve']

    @admin.action(description='Duyệt các món đã chọn')
    def approve(self, request, queryset):
        n = queryset.update(status='approved')
        reset_cache()
        self.message_user(request, f'Đã duyệt {n} món.', messages.SUCCESS)


@admin.register(PriceQuote)
class PriceQuoteAdmin(admin.ModelAdmin):
    list_display = ('ingredient', 'supplier', 'price', 'observed_on', 'kind', 'status', 'source_url')
    list_filter = ('kind', 'status', 'supplier')
    search_fields = ('ingredient__name', 'source_url')
    actions = ['accept', 'reject']

    @admin.action(description='Chấp nhận báo giá đã chọn')
    def accept(self, request, queryset):
        queryset.update(status='ok')
        reset_cache()

    @admin.action(description='Từ chối báo giá đã chọn')
    def reject(self, request, queryset):
        queryset.update(status='rejected')
        reset_cache()


for model in (Region, Category, StorageClass, Allergen, MarketNews):
    admin.site.register(model)


@admin.register(PriceSettings)
class PriceSettingsAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'min_ratio', 'max_ratio', 'stale_days', 'auto_apply', 'batch_limit')

    def has_add_permission(self, request):
        return not PriceSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
