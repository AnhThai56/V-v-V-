from django.conf import settings
from django.db import models


class Post(models.Model):
    TYPES = [('pass', 'Pass lại'), ('tang', 'Tặng'), ('gom', 'Gom đơn'), ('hoi', 'Hỏi đáp')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='posts')
    who = models.CharField(max_length=60)
    district = models.CharField(max_length=80, blank=True)
    dist = models.PositiveSmallIntegerField(default=200, help_text='Khoảng cách ước tính (m), mô phỏng')
    type = models.CharField(max_length=5, choices=TYPES, default='hoi')
    text = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ChatMessage(models.Model):
    """Trò chuyện theo khu vực (mô phỏng: chưa có kênh thời gian thực giữa nhiều người dùng)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='chat_messages')
    room = models.CharField(max_length=80, default='quanh-ban')
    who = models.CharField(max_length=60)
    text = models.CharField(max_length=500)
    mine = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
