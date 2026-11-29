from django.conf import settings
from django.db import models


class AIJob(models.Model):
    """Một việc AI chạy nền: tìm giá, nhập công thức, phân tích nguyên liệu, giải thích, trợ lý, sàng lọc sức khỏe."""
    KINDS = [('price_refresh', 'Cập nhật giá từ web'), ('price_compare', 'So sánh sản phẩm, chọn rẻ nhất'), ('recipe_import', 'Nhập công thức từ web'), ('pantry_parse', 'Hiểu nguyên liệu gõ tay'),
             ('explain', 'Giải thích thực đơn'), ('chat', 'Trợ lý'), ('triage', 'Sàng lọc ghi chú sức khỏe')]
    STATUS = [('queued', 'Đang chờ'), ('running', 'Đang chạy'), ('done', 'Xong'), ('error', 'Lỗi')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_jobs')
    kind = models.CharField(max_length=16, choices=KINDS)
    status = models.CharField(max_length=8, choices=STATUS, default='queued')
    mode = models.CharField(max_length=8, default='mock', help_text='live = gọi DeepSeek thật, mock = dữ liệu mẫu')
    params = models.JSONField(default=dict, blank=True)
    result = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=400, blank=True)
    search_calls = models.PositiveSmallIntegerField(default=0)
    fetch_calls = models.PositiveSmallIntegerField(default=0)
    tokens_in = models.PositiveIntegerField(default=0)
    tokens_out = models.PositiveIntegerField(default=0)
    cost = models.FloatField(default=0, help_text='Chi phí ước tính (USD) theo giá niêm yết, mức cao nhất')
    engines = models.CharField(max_length=60, blank=True, help_text='Công cụ tìm kiếm đã dùng')
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def cost_usd(self):
        return self.cost


class Citation(models.Model):
    """Nguồn của một kết quả AI. Kết quả không có nguồn thì không được dùng để tính."""
    job = models.ForeignKey(AIJob, on_delete=models.CASCADE, related_name='citations')
    url = models.URLField(max_length=500)
    title = models.CharField(max_length=200, blank=True)
    snippet = models.CharField(max_length=500, blank=True)
    retrieved_at = models.DateTimeField(auto_now_add=True)


class UserSource(models.Model):
    """Nguồn riêng người dùng tự thêm (siêu thị gần nhà, blog nấu ăn...) để AI ưu tiên tìm."""
    KINDS = [('price', 'Giá nguyên liệu'), ('recipe', 'Công thức')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sources')
    domain = models.CharField(max_length=120)
    label = models.CharField(max_length=80, blank=True)
    kind = models.CharField(max_length=6, choices=KINDS, default='price')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'domain', 'kind')]


class ChatTurn(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_turns')
    role = models.CharField(max_length=9)   # user | assistant
    content = models.TextField()
    sources = models.JSONField(default=list, blank=True)
    refused = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class MissingIngredient(models.Model):
    """Nguyên liệu mà công thức lấy từ web cần nhưng danh mục chưa có. Mỗi lần món bị từ chối vì thiếu nguyên liệu này thì tăng bộ đếm,
    để quản trị biết nên bổ sung nguyên liệu nào trước (thêm ở trang quản trị, kèm dinh dưỡng và dị ứng đúng)."""
    name = models.CharField('Tên nguyên liệu', max_length=80, unique=True)
    hits = models.PositiveIntegerField('Số lần cần', default=1)
    last_query = models.CharField('Món tìm gần nhất', max_length=120, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-hits', '-last_seen']
        verbose_name = 'nguyên liệu còn thiếu'
        verbose_name_plural = 'nguyên liệu còn thiếu trong danh mục'

    def __str__(self):
        return f'{self.name} ({self.hits})'
