"""Nạp danh mục mẫu (62 nguyên liệu, 61 món, 4 nhà bán, giá mô phỏng) từ apps/catalog/seed/catalog.json.

    python manage.py seed_catalog            # an toàn khi chạy lại: chỉ thêm cái còn thiếu, giữ báo giá AI
    python manage.py seed_catalog --reset    # xóa báo giá mô phỏng cũ và nạp lại theo ngày hôm nay
    python manage.py seed_catalog --if-empty # chỉ nạp khi chưa có nguyên liệu nào (dùng khi khởi động máy chủ, không đè chỉnh sửa của quản trị)

Chạy lại không kèm --if-empty sẽ ghi đè tên, dinh dưỡng, giá gốc của nguyên liệu mẫu bằng dữ liệu trong tệp seed.
"""
import json
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.catalog import SEED_FILE, reset_cache
from apps.catalog.models import (Allergen, Category, Dish, DishItem, Ingredient, MarketNews, PriceQuote, Region, StorageClass, Supplier)


class Command(BaseCommand):
    help = 'Nạp danh mục mẫu vào cơ sở dữ liệu'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Nạp lại báo giá mô phỏng theo ngày hôm nay')
        parser.add_argument('--if-empty', action='store_true', help='Chỉ nạp khi cơ sở dữ liệu chưa có nguyên liệu nào')

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts['if_empty'] and Ingredient.objects.exists():
            self.stdout.write('Danh mục đã có dữ liệu, bỏ qua.')
            return
        data = json.loads(SEED_FILE.read_text(encoding='utf-8'))
        today = date.today()

        for i, s in enumerate(data['suppliers']):
            site = s.get('site') or ''
            Supplier.objects.update_or_create(code=s['id'], defaults={
                'name': s['name'], 'bias': s['bias'], 'online': s['online'], 'site': site, 'order': i,
                'commission_rate': s.get('commission', 0),
            })
        for i, r in enumerate(data['regions']):
            Region.objects.update_or_create(code=r['id'], defaults={'name': r['name'], 'mul': r['mul'], 'order': i})
        for i, c in enumerate(data['cats']):
            Category.objects.update_or_create(code=c['id'], defaults={'label': c['label'], 'order': i})
        for code, st in data['storage'].items():
            StorageClass.objects.update_or_create(code=code, defaults={
                'name': st['name'], 'kho': st.get('kho'), 'mat': st.get('mat'), 'dong': st.get('dong'), 'tip': st.get('tip', '')})
        for i, a in enumerate(data['allergens']):
            Allergen.objects.update_or_create(code=a['id'], defaults={'name': a['name'], 'hidden': a['hidden'], 'cross': a['cross'], 'order': i})

        cats = {c.code: c for c in Category.objects.all()}
        stores = {s.code: s for s in StorageClass.objects.all()}
        sups = {s.code: s for s in Supplier.objects.all()}
        if opts['reset']:
            PriceQuote.objects.filter(kind='seed').delete()
        for i, g in enumerate(data['ing']):
            n = g['n']
            ing, _ = Ingredient.objects.update_or_create(code=g['id'], defaults={
                'name': g['name'], 'cat': cats[g['cat']], 'store': stores[g['store']], 'kind': g['kind'], 'unit': g['u'],
                'grams': g['grams'], 'price_per': g['pricePer'], 'base_price': g['base'], 'step': g['step'],
                'kcal': n['k'], 'protein': n['p'], 'fat': n['f'], 'carb': n['c'], 'fiber': n['fb'],
                'allergens': g['al'], 'may_contain': g['may'], 'hidden': g['hidden'], 'order': i,
            })
            for sid, price in g['prices'].items():
                if PriceQuote.objects.filter(ingredient=ing, supplier=sups[sid], kind='seed').exists():
                    continue
                sup = sups[sid]
                PriceQuote.objects.create(
                    ingredient=ing, supplier=sup, price=price, observed_on=today - timedelta(days=g['upd'][sid]), kind='seed',
                    source_url=f'https://{sup.site}' if sup.site else '', source_title='Giá mô phỏng theo mặt bằng bán lẻ (demo)')

        ings = {i.code: i for i in Ingredient.objects.all()}
        for i, d in enumerate(data['dishes']):
            dish, created = Dish.objects.update_or_create(code=d['id'], defaults={
                'name': d['name'], 'grp': d['grp'], 'sub': d['sub'], 'src': d['src'], 'steps': d['steps'], 'order': i})
            if created or not dish.items.exists():
                DishItem.objects.bulk_create([DishItem(dish=dish, ingredient=ings[iid], qty=q, order=j) for j, (iid, q) in enumerate(d['items'])])

        for i, n in enumerate(data['news']):
            MarketNews.objects.update_or_create(code=n['id'], defaults={
                'short': n['short'], 'days_ago': n['daysAgo'], 'tag': n['tag'], 'title': n['title'], 'body': n['body'],
                'ingredient_codes': n['ids'], 'pct': n['pct'], 'order': i})

        reset_cache()
        self.stdout.write(self.style.SUCCESS(
            f'Đã nạp: {Ingredient.objects.count()} nguyên liệu, {Dish.objects.count()} món, {Supplier.objects.count()} nhà bán, '
            f'{PriceQuote.objects.count()} báo giá.'))
