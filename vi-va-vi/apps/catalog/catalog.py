"""Danh mục (nguyên liệu, món, nhà bán, giá, hạn dùng, dị ứng) dạng thuần Python để engine dùng.

Hai nguồn nạp:
  - Catalog.from_seed(): file JSON đã xuất từ bản JS gốc (dùng cho test, không cần cơ sở dữ liệu)
  - Catalog.from_db():   đọc các model trong app catalog (giá lấy từ PriceQuote mới nhất)
Engine chỉ đọc, không sửa Catalog.
"""
import json
from pathlib import Path

SEED_FILE = Path(__file__).resolve().parent / 'seed' / 'catalog.json'


class Catalog:
    def __init__(self, data):
        self.suppliers = data['suppliers']                       # thứ tự a, b, c, d quan trọng (tính trung bình, hòa giá)
        self.sup = {s['id']: s for s in self.suppliers}
        self.regions = data['regions']
        self.cats = [c['id'] for c in data['cats']]              # thứ tự nhóm hàng dùng để sắp danh sách đi chợ
        self.cat_label = {c['id']: c['label'] for c in data['cats']}
        self.storage = data['storage']
        self.loc_label = data['loc_label']
        self.allergens = data['allergens']
        self.ing = {i['id']: i for i in data['ing']}
        self.dishes = data['dishes']
        self.dish = {d['id']: d for d in self.dishes}
        self.groups = data['groups']
        self.activity = data['activity']
        self.news = data['news']
        self.posts = data.get('posts', [])
        self.version = data.get('version', 'seed')

    @classmethod
    def from_seed(cls):
        return cls(json.loads(SEED_FILE.read_text(encoding='utf-8')))

    @classmethod
    def from_db(cls):
        from .loader import load_data
        return cls(load_data())


_cache = {}


def get_catalog(refresh=False):
    """Catalog dùng chung cho cả tiến trình. Đọc từ cơ sở dữ liệu, rỗng thì rơi về file seed.
    Dựng lại khi sang ngày mới (để "cập nhật n ngày trước" đúng) hoặc khi dữ liệu thay đổi."""
    from datetime import date
    today = date.today()
    if refresh or 'cat' not in _cache or _cache.get('day') != today:
        try:
            cat = Catalog.from_db()
            if not cat.ing:
                raise LookupError('empty')
        except Exception:
            cat = Catalog.from_seed()
        _cache['cat'] = cat
        _cache['day'] = today
    return _cache['cat']


def reset_cache():
    _cache.clear()
