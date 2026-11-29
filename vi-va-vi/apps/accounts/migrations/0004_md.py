"""Tạo dòng mặc định cho cấu hình gói, gói bếp ăn và quy tắc kinh doanh (giá trị giả định để demo, sửa ở trang quản trị)."""
from django.db import migrations

TIERS = {
    'free': dict(label='Miễn phí', price_vnd=0, plans_per_month=5, max_days=3, max_members=1, pantry_items=25, ai_lookups_per_day=3, ai_chat_per_day=5,
                 expiry_tracking=False, multi_store=False, monthly_analytics=False, advanced_personalization=False, ai_assistant=False),
    'premium': dict(label='Premium', price_vnd=49000, plans_per_month=300, max_days=7, max_members=8, pantry_items=500, ai_lookups_per_day=60,
                    ai_chat_per_day=100, expiry_tracking=True, multi_store=True, monthly_analytics=True, advanced_personalization=True, ai_assistant=True),
}
KITCHEN = [('S', 150, 990000), ('M', 300, 2490000), ('L', 500, 4990000)]


def create(apps, schema_editor):
    Plan, Kitchen, Business = (apps.get_model('accounts', n) for n in ('PlanConfig', 'KitchenTier', 'BusinessSettings'))
    for key, vals in TIERS.items():
        Plan.objects.get_or_create(key=key, defaults=vals)
    for key, mx, price in KITCHEN:
        Kitchen.objects.get_or_create(key=key, defaults={'max_portions': mx, 'price_vnd': price})
    if not Business.objects.exists():
        Business.objects.create()


class Migration(migrations.Migration):
    dependencies = [('accounts', '0003_kd')]
    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
