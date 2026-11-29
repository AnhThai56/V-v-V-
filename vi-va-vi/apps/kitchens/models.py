from django.conf import settings
from django.db import models


class Kitchen(models.Model):
    KINDS = [('school', 'Căng-tin trường học'), ('dorm', 'Bếp ăn ký túc xá'), ('industrial', 'Bếp ăn khu công nghiệp'),
             ('mealprep', 'Tiệm cơm / meal-prep healthy')]
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=12, choices=KINDS, default='industrial')
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='kitchens')
    portions = models.PositiveSmallIntegerField(default=100, help_text='Số suất mỗi bữa (50 đến 500)')
    meals_per_day = models.PositiveSmallIntegerField(default=1)
    budget_per_portion = models.PositiveIntegerField(default=25000, help_text='Ngân sách nguyên liệu cho mỗi suất (VND)')
    kcal_per_portion = models.PositiveSmallIntegerField(default=700, help_text='Năng lượng mục tiêu mỗi bữa chính do bếp trưởng/chuyên gia dinh dưỡng đặt')
    days = models.PositiveSmallIntegerField(default=5, help_text='Số ngày của một chu kỳ thực đơn')
    allergies = models.JSONField(default=list, blank=True)
    style = models.CharField(max_length=10, default='man')
    region = models.CharField(max_length=8, default='hcm')
    nutritionist_signed = models.BooleanField(default=False, help_text='Chuyên gia dinh dưỡng đã duyệt (bắt buộc với trường học)')
    subscribed_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    @property
    def tier(self):
        from apps.accounts.tiers import kitchen_tier_for
        return kitchen_tier_for(self.portions)['key']


class KitchenMember(models.Model):
    ROLES = [('owner', 'Chủ bếp'), ('chef', 'Bếp trưởng'), ('buyer', 'Thu mua')]
    kitchen = models.ForeignKey(Kitchen, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='kitchen_memberships')
    role = models.CharField(max_length=8, choices=ROLES, default='chef')

    class Meta:
        unique_together = [('kitchen', 'user')]


class KitchenPlan(models.Model):
    kitchen = models.ForeignKey(Kitchen, on_delete=models.CASCADE, related_name='plans')
    input = models.JSONField()
    plan = models.JSONField(null=True, blank=True)
    seed = models.PositiveIntegerField(default=1)
    today = models.DateField()
    status = models.CharField(max_length=12, default='ok')
    cost_per_portion = models.FloatField(null=True, blank=True)
    purchase_total = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
