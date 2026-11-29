from django.conf import settings


def site(request):
    """Biến dùng chung cho mọi template."""
    ctx = {
        'BRAND': 'Vị và Ví',
        'DEMO_MODE': settings.DEMO_MODE,
        'AI_LIVE': bool(settings.DEEPSEEK_API_KEY) and settings.AI_PROVIDER != 'mock',
        # công cụ có khóa, để nhãn "AI thật" ghi đúng DeepSeek hay DeepSeek + Tavily
        'AI_ENGINES': 'DeepSeek + Tavily' if getattr(settings, 'TAVILY_API_KEY', '') else 'DeepSeek',
    }
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        from apps.accounts.usage import profile_of
        profile = profile_of(user)
        ctx['my_profile'] = profile
        ctx['my_tier'] = profile.tier_key
        ctx['my_limits'] = profile.limits
        ctx['has_kitchen'] = user.kitchen_memberships.exists() if hasattr(user, 'kitchen_memberships') else False
    return ctx
