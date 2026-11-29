"""Quyền lợi, giá và quy tắc kinh doanh theo gói.

Giá trị thật nằm trong cơ sở dữ liệu (model PlanConfig, KitchenTier, BusinessSettings) và nhân viên sửa ở trang
"Quản lý giá → Gói và hạn mức" hoặc trang admin; không cần sửa code. Các số dưới đây chỉ là MẶC ĐỊNH khi chưa có dòng nào
trong cơ sở dữ liệu (cài mới, test) và là nguồn của migration tạo dòng ban đầu. Đều là giả định để demo.

Mỗi dòng của bảng so sánh trong tài liệu "Một số tính năng cần thêm" ứng với một khóa của gói.
"""
import time
from collections.abc import Mapping

DEFAULT_TIERS = {
    'free': {
        'label': 'Miễn phí', 'price_vnd': 0,
        'plans_per_month': 5,          # Lập thực đơn cơ bản
        'max_days': 3,
        'max_members': 1,              # Lọc dị ứng cho 1 người; nhiều thành viên là Premium
        'pantry_items': 25,            # Quản lý nguyên liệu cơ bản
        'expiry_tracking': False,      # Theo dõi tồn kho, hạn dùng nâng cao
        'multi_store': False,          # Tối ưu giá mua nhiều cửa hàng
        'monthly_analytics': False,    # Phân tích chi tiêu theo tháng
        'advanced_personalization': False,   # Cá nhân hóa thực đơn nâng cao
        'ai_lookups_per_day': 3,       # Lượt AI tìm giá / công thức trên web
        'ai_chat_per_day': 5,
        'ai_assistant': False,
    },
    'premium': {
        'label': 'Premium', 'price_vnd': 49000,
        'plans_per_month': 300,        # "không giới hạn hợp lý": trần chống lạm dụng
        'max_days': 7,
        'max_members': 8,
        'pantry_items': 500,
        'expiry_tracking': True,
        'multi_store': True,
        'monthly_analytics': True,
        'advanced_personalization': True,
        'ai_lookups_per_day': 60,
        'ai_chat_per_day': 100,
        'ai_assistant': True,
    },
}
DEFAULT_KITCHEN = [{'key': 'S', 'max_portions': 150, 'price_vnd': 990000}, {'key': 'M', 'max_portions': 300, 'price_vnd': 2490000},
                   {'key': 'L', 'max_portions': 500, 'price_vnd': 4990000}]
DEFAULT_BUSINESS = {'free_ship_from': 300000, 'ship_fee': 15000, 'premium_days': 30, 'kitchen_trial_days': 14, 'kitchen_days': 30}
KITCHEN_MIN_PORTIONS, KITCHEN_MAX_PORTIONS = 50, 500

# Bảng so sánh hiển thị ở trang giá và trang nâng cấp: (tính năng miễn phí, tính năng Premium)
COMPARE_ROWS = [
    ('Lập thực đơn cơ bản', 'Lập thực đơn không giới hạn hợp lý'),
    ('Tính ngân sách', 'Phân tích chi tiêu theo tháng'),
    ('Lọc dị ứng', 'Quản lý thực đơn nhiều thành viên'),
    ('Danh sách đi chợ', 'Tối ưu giá mua nhiều cửa hàng'),
    ('Quản lý nguyên liệu cơ bản', 'Theo dõi tồn kho và hạn sử dụng nâng cao'),
    ('Một số mẫu thực đơn', 'Cá nhân hóa thực đơn nâng cao'),
]

USAGE_LIMIT_KEY = {
    'plan': ('plans_per_month', 'month'),
    'ai_lookup': ('ai_lookups_per_day', 'day'),
    'ai_chat': ('ai_chat_per_day', 'day'),
}

TTL = 20          # giây: nhiều tiến trình cùng chạy thì cấu hình mới có hiệu lực sau tối đa chừng này
_cache = {'at': 0.0, 'data': None}


def clear_cache():
    _cache['at'] = 0.0
    _cache['data'] = None


def _load():
    data = {'tiers': {k: dict(v) for k, v in DEFAULT_TIERS.items()}, 'kitchen': [dict(x) for x in DEFAULT_KITCHEN], 'business': dict(DEFAULT_BUSINESS)}
    try:
        from .models import BusinessSettings, KitchenTier, PlanConfig
        for p in PlanConfig.objects.all():
            if p.key in data['tiers']:
                row = data['tiers'][p.key]
                for f in p.FIELDS:
                    row[f] = getattr(p, f)
        kt = [{'key': k.key, 'max_portions': k.max_portions, 'price_vnd': k.price_vnd} for k in KitchenTier.objects.order_by('max_portions')]
        if kt:
            data['kitchen'] = kt
        b = BusinessSettings.objects.first()
        if b:
            data['business'] = {f: getattr(b, f) for f in DEFAULT_BUSINESS}
    except Exception:
        pass                     # chưa có bảng (đang migrate) hoặc không có cơ sở dữ liệu: dùng mặc định
    prev = KITCHEN_MIN_PORTIONS
    for t in data['kitchen']:
        t['min_portions'] = prev
        t['label'] = f'{prev}–{t["max_portions"]} suất'
        prev = t['max_portions']
    return data


def _data():
    if _cache['data'] is None or time.monotonic() - _cache['at'] > TTL:
        _cache['data'], _cache['at'] = _load(), time.monotonic()
    return _cache['data']


class _TierMap(Mapping):
    """TIERS['premium']['max_days']: đọc từ cơ sở dữ liệu (có đệm ngắn), dùng như một dict."""

    def __getitem__(self, key):
        return _data()['tiers'][key]

    def __iter__(self):
        return iter(_data()['tiers'])

    def __len__(self):
        return len(_data()['tiers'])


TIERS = _TierMap()


def premium_price():
    return _data()['tiers']['premium']['price_vnd']


def kitchen_tiers():
    return _data()['kitchen']


def kitchen_tier_for(portions):
    for t in kitchen_tiers():
        if portions <= t['max_portions']:
            return t
    return kitchen_tiers()[-1]


def business():
    return _data()['business']
