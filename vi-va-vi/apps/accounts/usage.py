"""Đếm và kiểm tra hạn mức dùng theo gói (lượt lập thực đơn, lượt AI)."""
from dataclasses import dataclass

from django.utils import timezone

from .models import Profile, UsageEvent
from .tiers import USAGE_LIMIT_KEY


def profile_of(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


@dataclass
class Quota:
    ok: bool
    used: int
    limit: int
    period: str  # 'day' | 'month'

    @property
    def left(self):
        return max(0, self.limit - self.used)

    @property
    def message(self):
        unit = 'hôm nay' if self.period == 'day' else 'tháng này'
        return f'Bạn đã dùng hết {self.limit} lượt {unit} của gói hiện tại.'


def _period_start(period):
    now = timezone.localtime()
    if period == 'day':
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def quota(user, kind):
    key, period = USAGE_LIMIT_KEY[kind]
    limit = profile_of(user).limits[key]
    used = UsageEvent.objects.filter(user=user, kind=kind, created_at__gte=_period_start(period)).count()
    return Quota(ok=used < limit, used=used, limit=limit, period=period)


def record(user, kind):
    UsageEvent.objects.create(user=user, kind=kind)
