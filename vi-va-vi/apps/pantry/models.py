from django.conf import settings
from django.db import models


class PantryItem(models.Model):
    """Nguyên liệu đang có ở nhà (tủ lạnh). Được trừ khỏi tiền đi chợ khi lập thực đơn."""
    LOCS = [('kho', 'Nhiệt độ phòng'), ('mat', 'Ngăn mát'), ('dong', 'Ngăn đông')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='pantry')
    ingredient = models.ForeignKey('catalog.Ingredient', on_delete=models.CASCADE)
    qty = models.FloatField(help_text='Theo đơn vị gốc của nguyên liệu (g, ml hoặc cái)')
    added = models.DateField(help_text='Ngày mua / ngày cho vào tủ')
    loc = models.CharField(max_length=4, choices=LOCS, default='mat')
    note = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['ingredient__order', 'added']

    def as_engine(self):
        return {'uid': str(self.pk), 'ing': self.ingredient.code, 'qty': self.qty, 'added': self.added.isoformat(), 'loc': self.loc}
