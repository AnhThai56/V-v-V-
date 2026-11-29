from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.accounts'

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_delete, post_save

        from . import models, tiers

        def make_profile(sender, instance, created, **kwargs):
            if created:
                models.Profile.objects.get_or_create(user=instance)

        post_save.connect(make_profile, sender=get_user_model(), dispatch_uid='accounts.make_profile')

        # Sửa gói, giá, quy tắc ở trang quản trị có hiệu lực ngay trong tiến trình đang chạy
        def clear(sender, **kwargs):
            tiers.clear_cache()

        for m in (models.PlanConfig, models.KitchenTier, models.BusinessSettings):
            post_save.connect(clear, sender=m, dispatch_uid=f'accounts.clear.save.{m.__name__}')
            post_delete.connect(clear, sender=m, dispatch_uid=f'accounts.clear.del.{m.__name__}')
