from django.conf import settings
from django.db import models


class PlanRecord(models.Model):
    """Một thực đơn đã lập. Lưu đủ đầu vào + hạt giống + thực đơn để dựng lại báo cáo y hệt (engine tất định)."""
    STATUS = [('ok', 'Có thực đơn'), ('infeasible', 'Ngân sách không đủ'), ('missing', 'Dữ liệu chưa đủ'), ('blocked', 'Bị từ chối')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='plans')
    title = models.CharField(max_length=120, blank=True)
    input = models.JSONField()
    fridge = models.JSONField(default=list, help_text='Ảnh chụp tủ lạnh tại lúc lập thực đơn')
    today = models.DateField()
    seed = models.PositiveIntegerField(default=1)
    plan = models.JSONField(null=True, blank=True, help_text='Thực đơn (kể cả danh sách món đã thử đổi)')
    fallback_min = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=STATUS, default='ok')
    budget = models.PositiveIntegerField(default=0)
    purchase = models.FloatField(null=True, blank=True, help_text='Tiền đi chợ thực tế (đã làm tròn theo đơn vị bán)')
    consumption = models.FloatField(null=True, blank=True)
    people = models.PositiveSmallIntegerField(default=1)
    days = models.PositiveSmallIntegerField(default=1)
    shop_done = models.JSONField(default=dict, blank=True)
    shopped = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title or "Thực đơn"} #{self.pk}'
