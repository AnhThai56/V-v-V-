from datetime import date, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from .tiers import TIERS


class Profile(models.Model):
    TIER_CHOICES = [('free', 'Miễn phí'), ('premium', 'Premium')]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    tier = models.CharField(max_length=10, choices=TIER_CHOICES, default='free')
    premium_until = models.DateField(null=True, blank=True)
    district = models.CharField('Khu vực', max_length=80, blank=True, help_text='Dùng để tìm người quanh bạn trong cộng đồng')
    saved_input = models.JSONField(null=True, blank=True, help_text='Đầu vào lần lập thực đơn gần nhất (thành viên, dị ứng...) để điền sẵn')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user} ({self.tier})'

    @property
    def is_premium(self):
        return self.tier == 'premium' and (self.premium_until is None or self.premium_until >= date.today())

    @property
    def tier_key(self):
        return 'premium' if self.is_premium else 'free'

    @property
    def limits(self):
        return TIERS[self.tier_key]

    def grant_premium(self, days=30):
        start = max(date.today(), self.premium_until or date.today())
        self.tier = 'premium'
        self.premium_until = start + timedelta(days=days)
        self.save(update_fields=['tier', 'premium_until'])

    def cancel_premium(self):
        self.tier = 'free'
        self.premium_until = None
        self.save(update_fields=['tier', 'premium_until'])


class UsageEvent(models.Model):
    """Đếm lượt dùng có hạn mức: lập thực đơn (tháng), AI tìm kiếm và AI trò chuyện (ngày)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='usage')
    kind = models.CharField(max_length=20)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=['user', 'kind', 'created_at'])]


class MockPayment(models.Model):
    """Thanh toán GIẢ LẬP cho bản demo. Chưa nối cổng thanh toán thật (xem README)."""
    STATUS = [('paid', 'Đã thanh toán (mô phỏng)'), ('refunded', 'Đã hoàn')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mock_payments')
    product = models.CharField(max_length=30)       # premium | kitchen-S | kitchen-M | kitchen-L
    amount_vnd = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=STATUS, default='paid')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} {self.product} {self.amount_vnd}'


class PlanConfig(models.Model):
    """Giá và hạn mức của một gói (Miễn phí, Premium). Sửa ở trang Quản lý giá → Gói và hạn mức."""
    FIELDS = ['label', 'price_vnd', 'plans_per_month', 'max_days', 'max_members', 'pantry_items', 'ai_lookups_per_day', 'ai_chat_per_day',
              'expiry_tracking', 'multi_store', 'monthly_analytics', 'advanced_personalization', 'ai_assistant']
    key = models.CharField(max_length=10, unique=True, choices=[('free', 'Miễn phí'), ('premium', 'Premium')])
    label = models.CharField('Tên gói', max_length=40)
    price_vnd = models.PositiveIntegerField('Giá mỗi tháng (đ)', default=0)
    plans_per_month = models.PositiveIntegerField('Số thực đơn mỗi tháng', default=5)
    max_days = models.PositiveSmallIntegerField('Số ngày tối đa mỗi thực đơn (1–14)', default=3)
    max_members = models.PositiveSmallIntegerField('Số thành viên tối đa mỗi hộ (1–10)', default=1)
    pantry_items = models.PositiveIntegerField('Số loại nguyên liệu trong tủ lạnh', default=25)
    ai_lookups_per_day = models.PositiveIntegerField('Lượt AI tìm giá và công thức mỗi ngày', default=3)
    ai_chat_per_day = models.PositiveIntegerField('Lượt hỏi trợ lý AI mỗi ngày', default=5)
    expiry_tracking = models.BooleanField('Theo dõi tồn kho, hạn dùng nâng cao', default=False)
    multi_store = models.BooleanField('Tối ưu giá mua nhiều cửa hàng', default=False)
    monthly_analytics = models.BooleanField('Phân tích chi tiêu theo tháng', default=False)
    advanced_personalization = models.BooleanField('Cá nhân hóa thực đơn nâng cao', default=False)
    ai_assistant = models.BooleanField('Trợ lý AI tìm web có trích dẫn', default=False)

    class Meta:
        ordering = ['id']
        verbose_name = 'cấu hình gói'
        verbose_name_plural = 'cấu hình gói'

    def __str__(self):
        return f'{self.label} ({self.key})'


class KitchenTier(models.Model):
    """Gói bếp ăn theo quy mô suất. Mỗi gói bao phủ từ số suất tối đa của gói trước đến max_portions."""
    key = models.CharField(max_length=2, unique=True)
    max_portions = models.PositiveSmallIntegerField('Số suất tối đa mỗi bữa (50–500)')
    price_vnd = models.PositiveIntegerField('Giá mỗi tháng (đ)')

    class Meta:
        ordering = ['max_portions']
        verbose_name = 'gói bếp ăn'
        verbose_name_plural = 'gói bếp ăn'

    def __str__(self):
        return f'{self.key}: đến {self.max_portions} suất'


class BusinessSettings(models.Model):
    """Quy tắc kinh doanh chung (một dòng duy nhất)."""
    free_ship_from = models.PositiveIntegerField('Miễn phí giao từ (đ)', default=300000)
    ship_fee = models.PositiveIntegerField('Phí giao khi dưới mức miễn phí (đ)', default=15000)
    premium_days = models.PositiveSmallIntegerField('Số ngày mỗi lần mua Premium', default=30)
    kitchen_trial_days = models.PositiveSmallIntegerField('Số ngày dùng thử bếp ăn', default=14)
    kitchen_days = models.PositiveSmallIntegerField('Số ngày mỗi lần gia hạn bếp ăn', default=30)

    class Meta:
        verbose_name = 'quy tắc kinh doanh'
        verbose_name_plural = 'quy tắc kinh doanh'

    def __str__(self):
        return 'Quy tắc kinh doanh'
