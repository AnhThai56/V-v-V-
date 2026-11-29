from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.accounts import usage
from apps.planner.engine import hash01

from .models import ChatMessage, Post

# Người hàng xóm mô phỏng trả lời trong khung trò chuyện (bản demo chưa có kênh thời gian thực giữa nhiều người dùng)
NEIGHBORS = ['Chị Lan', 'Cô Hà', 'Minh (sinh viên)', 'Bếp nhà Vy']
REPLIES = [
    'Mình còn nè, bạn ghé lấy trước 8 giờ tối nhé.',
    'Được bạn ơi, nhắn mình giờ nào tiện nha.',
    'Để mình kiểm tra lại rồi báo bạn ngay.',
    'Cảm ơn bạn! Mình để ở cổng, bạn ghé lấy giúp.',
    'Mình cũng đang cần gom đơn, bạn tham gia luôn nhé.',
]


def _room(user):
    return usage.profile_of(user).district.strip().lower().replace(' ', '-') or 'quanh-ban'


def _chat_ctx(request):
    room = _room(request.user)
    msgs = list(ChatMessage.objects.filter(room=room).order_by('-created_at')[:40])[::-1]
    return {'msgs': msgs, 'room': room, 'district': usage.profile_of(request.user).district}


@login_required
def home(request):
    kind = request.GET.get('loai', '')
    posts = Post.objects.all()
    if kind in dict(Post.TYPES):
        posts = posts.filter(type=kind)
    return render(request, 'community/home.html', {'nav': 'community', 'posts': posts[:30], 'types': Post.TYPES, 'kind': kind, **_chat_ctx(request)})


@login_required
@require_POST
def post(request):
    text = request.POST.get('text', '').strip()[:500]
    kind = request.POST.get('type', 'hoi')
    if text and kind in dict(Post.TYPES):
        prof = usage.profile_of(request.user)
        Post.objects.create(user=request.user, who=request.user.get_username(), district=prof.district, dist=0, type=kind, text=text)
    posts = Post.objects.all()[:30]
    return render(request, 'community/_posts.html', {'posts': posts})


@login_required
@require_POST
def chat(request):
    text = request.POST.get('text', '').strip()[:500]
    if text:
        room = _room(request.user)
        ChatMessage.objects.create(user=request.user, room=room, who=request.user.get_username(), text=text, mine=True)
        h = hash01(text)
        ChatMessage.objects.create(room=room, who=NEIGHBORS[int(h * len(NEIGHBORS))], text=REPLIES[int(h * 1000) % len(REPLIES)])
    return render(request, 'community/_chat.html', _chat_ctx(request))
