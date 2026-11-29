from django.conf import settings
from django.db import models


class CartHandoff(models.Model):
    """Một lần "Đặt mua phương án rẻ nhất": chuyển danh sách đi chợ sang giỏ hàng của một nhà bán.

    Bản demo: trang giỏ hàng đối tác là mô phỏng. Hoa hồng ghi nhận là ƯỚC TÍNH (tỉ lệ x giá trị đơn)
    và chỉ thành "đã xác nhận" khi đối tác báo đơn hoàn tất; khách luôn trả đúng giá niêm yết.
    """
    STATUS = [('created', 'Đã tạo giỏ'), ('opened', 'Đã mở trang đối tác'), ('confirmed', 'Đối tác xác nhận đơn'), ('cancelled', 'Hủy')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='handoffs')
    plan = models.ForeignKey('planner.PlanRecord', null=True, blank=True, on_delete=models.SET_NULL, related_name='handoffs')
    supplier = models.ForeignKey('catalog.Supplier', on_delete=models.PROTECT)
    ref_code = models.CharField(max_length=20, unique=True)
    items = models.JSONField(default=list)
    subtotal = models.PositiveIntegerField(default=0, help_text='Giá trị hàng theo giá niêm yết (VND)')
    delivery_fee = models.PositiveIntegerField(default=0)
    commission_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0)
    est_commission = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=STATUS, default='created')
    split_group = models.CharField(max_length=20, blank=True, help_text='Nhóm các giỏ khi mua nhiều cửa hàng (Premium)')
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.ref_code} · {self.supplier}'
