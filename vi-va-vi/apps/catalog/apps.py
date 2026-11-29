from django.apps import AppConfig


class CatalogConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.catalog'

    def ready(self):
        # Mọi thay đổi giá, món, nguyên liệu đều làm Catalog dùng chung được dựng lại ở lần dùng kế tiếp
        from django.db.models.signals import post_delete, post_save

        from . import models
        from .catalog import reset_cache

        def _reset(sender, **kwargs):
            reset_cache()

        for m in (models.PriceQuote, models.Dish, models.DishItem, models.Ingredient, models.Supplier, models.MarketNews, models.Region):
            post_save.connect(_reset, sender=m, dispatch_uid=f'catalog.reset.save.{m.__name__}')
            post_delete.connect(_reset, sender=m, dispatch_uid=f'catalog.reset.del.{m.__name__}')
