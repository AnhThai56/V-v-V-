"""Tạo dữ liệu demo: 3 tài khoản dùng thử (Miễn phí, Premium, Bếp ăn), tủ lạnh mẫu, tin cộng đồng, một bếp ăn.

    python manage.py seed_demo

Tài khoản demo KHÔNG có mật khẩu (chỉ vào được bằng nút "Dùng thử" khi DEMO_MODE bật). Muốn có tài khoản quản trị:
    python manage.py createsuperuser
"""
import json
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.catalog.catalog import SEED_FILE
from apps.catalog.models import Ingredient
from apps.community.models import ChatMessage, Post
from apps.kitchens.models import Kitchen, KitchenMember
from apps.pantry.models import PantryItem
from apps.pantry.views import SAMPLE
from apps.planner import services

User = get_user_model()


class Command(BaseCommand):
    help = 'Tạo dữ liệu demo'

    def handle(self, *args, **opts):
        if not Ingredient.objects.exists():
            call_command('seed_catalog')
        today = date.today()
        eng = services.engine()

        def mk(username, email, district=''):
            u, created = User.objects.get_or_create(username=username, defaults={'email': email})
            if created:
                u.set_unusable_password()
                u.save()
            u.profile.district = district
            u.profile.save(update_fields=['district'])
            return u

        free = mk('demo_free', 'free@example.com', 'Quận 1')
        prem = mk('demo_premium', 'premium@example.com', 'Quận 1')
        bep = mk('demo_bep', 'bep@example.com', 'Thủ Đức')
        from apps.accounts.tiers import business
        prem.profile.grant_premium(business()['premium_days'])
        # Nhân viên dùng thử để xem trang Quản lý giá. Không có mật khẩu; chỉ vào được bằng nút "Dùng thử" khi DEMO_MODE bật.
        adm = mk('demo_admin', 'admin@example.com')
        if not (adm.is_staff and adm.is_superuser):
            adm.is_staff = adm.is_superuser = True
            adm.save(update_fields=['is_staff', 'is_superuser'])

        for u in (free, prem):
            if not u.pantry.exists():
                for code, qty, ago in SAMPLE:
                    PantryItem.objects.create(user=u, ingredient=Ingredient.objects.get(code=code), qty=qty,
                                              added=today - timedelta(days=ago), loc=eng.default_loc(code))

        if not Kitchen.objects.filter(owner=bep).exists():
            k = Kitchen.objects.create(name='Căng-tin Trường Demo', kind='school', owner=bep, portions=200, meals_per_day=1, budget_per_portion=22000,
                                       kcal_per_portion=650, days=5, allergies=['haisan', 'dau_phong'], subscribed_until=today + timedelta(days=14))
            KitchenMember.objects.create(kitchen=k, user=bep, role='owner')

        if not Post.objects.exists():
            posts = json.loads(SEED_FILE.read_text(encoding='utf-8'))['posts']
            from django.utils import timezone
            for p in posts:
                row = Post.objects.create(who=p['who'], dist=p['dist'], type=p['type'], text=p['text'], district='Quận 1')
                Post.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(minutes=p['mins']))
        for room in ('quan-1', 'quanh-ban', 'thu-duc'):
            if not ChatMessage.objects.filter(room=room).exists():
                ChatMessage.objects.create(room=room, who='Chị Lan', text='Chào cả nhà, hôm nay ai đi chợ gần đây không?')
                ChatMessage.objects.create(room=room, who='Cô Hà', text='Mình gom đơn gạo bao 10 kg, bạn nào tham gia nhắn mình nhé.')
        self.stdout.write(self.style.SUCCESS('Đã tạo demo_free, demo_premium, demo_bep cùng dữ liệu mẫu.'))
