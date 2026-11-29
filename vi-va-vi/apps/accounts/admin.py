from django.contrib import admin

from .models import MockPayment, Profile, UsageEvent


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'tier', 'premium_until', 'district', 'created_at')
    list_filter = ('tier',)
    search_fields = ('user__username', 'user__email')


@admin.register(UsageEvent)
class UsageEventAdmin(admin.ModelAdmin):
    list_display = ('user', 'kind', 'created_at')
    list_filter = ('kind',)


@admin.register(MockPayment)
class MockPaymentAdmin(admin.ModelAdmin):
    list_display = ('user', 'product', 'amount_vnd', 'status', 'created_at')
    list_filter = ('product', 'status')


from .models import BusinessSettings, KitchenTier, PlanConfig  # noqa: E402


@admin.register(PlanConfig)
class PlanConfigAdmin(admin.ModelAdmin):
    list_display = ('label', 'key', 'price_vnd', 'plans_per_month', 'max_days', 'max_members', 'ai_lookups_per_day')

    def has_add_permission(self, request):
        return False                      # chỉ có 2 gói: Miễn phí và Premium

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(KitchenTier)
class KitchenTierAdmin(admin.ModelAdmin):
    list_display = ('key', 'max_portions', 'price_vnd')


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not BusinessSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
