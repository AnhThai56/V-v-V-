"""Danh mục dữ liệu: nhà bán, nguyên liệu, món, giá có nguồn và ngày cập nhật.

Mọi giá đều là một PriceQuote có: ngày quan sát, đường dẫn nguồn, loại nguồn (seed mô phỏng / AI tìm trên web / nhập tay)
và trạng thái duyệt. Engine chỉ dùng báo giá mới nhất ở trạng thái "ok".
"""
from django.conf import settings
from django.db import models


class Supplier(models.Model):
    code = models.CharField(max_length=8, unique=True)
    name = models.CharField(max_length=80)
    bias = models.FloatField(default=0, help_text='Chênh lệch giá trung bình giả định (dữ liệu mô phỏng)')
    online = models.BooleanField(default=True, help_text='Có giao hàng / đặt online')
    site = models.CharField(max_length=120, blank=True, help_text='Tên miền, ví dụ bachhoaxanh.com')
    commission_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0,
                                          help_text='Hoa hồng giả định khi đặt qua nút "Đặt mua" (0,05 = 5%)')
    cart_url = models.CharField(max_length=300, blank=True, help_text='Mẫu đường dẫn giỏ hàng/đối tác, nếu có')
    order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class Region(models.Model):
    code = models.CharField(max_length=8, unique=True)
    name = models.CharField(max_length=60)
    mul = models.FloatField(default=1)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class Category(models.Model):
    code = models.CharField(max_length=12, unique=True)
    label = models.CharField(max_length=60)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.label


class StorageClass(models.Model):
    code = models.CharField(max_length=12, unique=True)
    name = models.CharField(max_length=80)
    kho = models.PositiveSmallIntegerField('Ngày ở nhiệt độ phòng', null=True, blank=True)
    mat = models.PositiveSmallIntegerField('Ngày ở ngăn mát', null=True, blank=True)
    dong = models.PositiveSmallIntegerField('Ngày ở ngăn đông', null=True, blank=True)
    tip = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Allergen(models.Model):
    code = models.CharField(max_length=12, unique=True)
    name = models.CharField(max_length=80)
    hidden = models.TextField('Nguồn ẩn', blank=True)
    cross = models.TextField('Nguy cơ nhiễm chéo', blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class Ingredient(models.Model):
    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=80)
    cat = models.ForeignKey(Category, on_delete=models.PROTECT)
    store = models.ForeignKey(StorageClass, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, help_text='thit, ca, haisan, trung, chay, sua: dùng cho lọc kiểu ăn')
    unit = models.CharField(max_length=8, help_text='g, ml, quả, hộp, miếng, ổ')
    grams = models.FloatField(help_text='Số gam (hoặc tỉ trọng) cho 1 đơn vị')
    price_per = models.PositiveIntegerField(help_text='Giá niêm yết tính cho bao nhiêu đơn vị (1000 = kg/lít, 1 = cái)')
    base_price = models.PositiveIntegerField(help_text='Giá tham chiếu (VND) cho price_per đơn vị')
    step = models.PositiveIntegerField(help_text='Bước mua tối thiểu (đơn vị gốc)')
    kcal = models.FloatField(); protein = models.FloatField(); fat = models.FloatField()
    carb = models.FloatField(); fiber = models.FloatField()
    allergens = models.JSONField(default=list, blank=True)
    may_contain = models.JSONField(default=list, blank=True)
    hidden = models.BooleanField(default=False, help_text='Có thể chứa thành phần gây dị ứng không lộ rõ')
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class Dish(models.Model):
    GROUPS = [('tb', 'Tinh bột'), ('man', 'Món mặn'), ('rau', 'Rau / canh'), ('sang', 'Bữa sáng'), ('nhe', 'Ăn nhẹ')]
    STATUS = [('approved', 'Đã duyệt'), ('pending', 'Chờ duyệt'), ('rejected', 'Từ chối')]
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    grp = models.CharField(max_length=5, choices=GROUPS)
    sub = models.CharField(max_length=20, blank=True)
    src = models.CharField(max_length=10, default='-', help_text='Nguồn đạm chính, để tránh lặp món')
    steps = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default='approved')
    source_url = models.URLField(blank=True, help_text='Nơi AI lấy công thức, nếu có')
    source_title = models.CharField(max_length=200, blank=True)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class DishItem(models.Model):
    dish = models.ForeignKey(Dish, on_delete=models.CASCADE, related_name='items')
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT)
    qty = models.FloatField(help_text='Lượng cho 1 khẩu phần, theo đơn vị của nguyên liệu')
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']


class PriceQuote(models.Model):
    KIND = [('seed', 'Mô phỏng'), ('ai', 'AI tìm trên web'), ('manual', 'Nhập tay')]
    STATUS = [('ok', 'Dùng được'), ('review', 'Cần xác nhận'), ('rejected', 'Từ chối')]
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name='quotes')
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name='quotes')
    price = models.FloatField(help_text='VND cho price_per đơn vị của nguyên liệu')
    observed_on = models.DateField()
    kind = models.CharField(max_length=8, choices=KIND, default='seed')
    status = models.CharField(max_length=8, choices=STATUS, default='ok')
    source_url = models.URLField(max_length=500, blank=True)
    source_title = models.CharField(max_length=200, blank=True)
    note = models.CharField(max_length=300, blank=True, help_text='Lý do cần xác nhận, độ tin cậy, đơn vị gốc trên trang')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-observed_on', '-id']
        indexes = [models.Index(fields=['ingredient', 'supplier', 'status', '-observed_on'])]

    def __str__(self):
        return f'{self.ingredient} · {self.supplier} · {self.price:g}'


class PriceSettings(models.Model):
    """Cài đặt chung của việc lấy giá từ web (một dòng duy nhất, sửa ở trang Quản lý giá)."""
    min_ratio = models.FloatField('Giá thấp nhất so với giá tham chiếu', default=0.35, help_text='Giá AI thấp hơn mức này (nhân giá tham chiếu) thì chờ xác nhận')
    max_ratio = models.FloatField('Giá cao nhất so với giá tham chiếu', default=3.0, help_text='Giá AI cao hơn mức này thì chờ xác nhận')
    stale_days = models.PositiveSmallIntegerField('Số ngày coi là quá hạn', default=7)
    auto_apply = models.BooleanField('Tự áp dụng giá có nguồn hợp lệ', default=True,
                                     help_text='Bật: giá AI qua kiểm tra được dùng ngay. Tắt: mọi giá AI đều chờ nhân viên duyệt')
    batch_limit = models.PositiveSmallIntegerField('Số lần tìm và đọc trang tối đa mỗi lượt', default=60)
    ENGINES = [('auto', 'Tự động: Tavily trước (nếu có khóa), DeepSeek dự phòng'), ('tavily', 'Chỉ Tavily'), ('deepseek', 'Chỉ DeepSeek Search và Fetch')]
    search_engine = models.CharField('Công cụ tìm và đọc trang', max_length=10, choices=ENGINES, default='auto')

    class Meta:
        verbose_name = 'cài đặt lấy giá'
        verbose_name_plural = 'cài đặt lấy giá'

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'Cài đặt lấy giá'


class MarketNews(models.Model):
    code = models.CharField(max_length=8, unique=True)
    short = models.CharField(max_length=60, blank=True)
    days_ago = models.PositiveSmallIntegerField(default=0)
    tag = models.CharField(max_length=20)
    title = models.CharField(max_length=200)
    body = models.TextField()
    ingredient_codes = models.JSONField(default=list, blank=True)
    pct = models.FloatField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    source_url = models.URLField(blank=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'market news'

    def __str__(self):
        return self.title
