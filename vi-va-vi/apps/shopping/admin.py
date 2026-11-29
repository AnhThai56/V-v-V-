from django.contrib import admin

from .models import CartHandoff


@admin.register(CartHandoff)
class CartHandoffAdmin(admin.ModelAdmin):
    list_display = ('ref_code', 'user', 'supplier', 'subtotal', 'commission_rate', 'est_commission', 'status', 'created_at')
    list_filter = ('status', 'supplier')
    search_fields = ('ref_code', 'user__username')
