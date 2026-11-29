import json

from django import template
from django.templatetags.static import static
from django.utils.safestring import mark_safe

from apps.web import fmt

register = template.Library()


@register.filter
def vnd(v):
    return fmt.vnd(v)


@register.filter
def num(v, d=0):
    return fmt.num(v, int(d))


@register.filter
def kfmt(v):
    return fmt.kfmt(v)


@register.filter
def get(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.filter
def verbose(obj, field):
    """Tên hiển thị của một trường model, ví dụ {{ settings|verbose:'stale_days' }}."""
    return obj._meta.get_field(field).verbose_name


@register.filter
def pct(v, total):
    try:
        return max(0, min(100, v / total * 100))
    except (TypeError, ZeroDivisionError):
        return 0


@register.simple_tag
def dish_photo(code):
    return static(f'img/d/{code}.jpg')


@register.simple_tag
def ing_photo(code):
    return static(f'img/i/{code}.jpg')


@register.filter
def jsattr(obj):
    """Đưa dữ liệu (dict/list) vào thuộc tính data-* an toàn: JSON đã escape ký tự đặc biệt của HTML."""
    s = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
    return mark_safe(s.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;').replace('>', '&gt;'))
