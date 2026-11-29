"""Đầu vào lập thực đơn: kịch bản mẫu, đọc form, làm sạch và kiểm tra hạn mức gói."""
import copy
from datetime import date, timedelta

from .engine import group_goal

SEX = {'nam': 'Nam', 'nu': 'Nữ'}
GOAL = {'normal': 'Bình thường', 'lose': 'Cần giảm cân', 'gain': 'Cần tăng cân'}
STYLE = {'man': 'Ăn mặn', 'chay': 'Chay trứng sữa', 'thuanchay': 'Thuần chay'}


def M(name, sex, age, height, weight, activity, goal, **extra):
    m = {'name': name, 'sex': sex, 'age': age, 'height': height, 'weight': weight, 'activity': activity, 'goal': goal,
         'preg': False, 'breast': False, 'chronic': False, 'severe': False}
    m.update(extra)
    return m


def base_input(today):
    return {
        'budget': 400000, 'days': 3, 'meals': 3, 'snack': False, 'region': 'hcm', 'start': (today + timedelta(days=1)).isoformat(),
        'members': [M('Vợ', 'nu', 30, 158, 60, 'nhe', 'lose'), M('Chồng', 'nam', 32, 168, 68, 'vua', 'lose')],
        'allergies': ['haisan'], 'strict': False, 'style': 'man', 'prefs': {}, 'tolerance': 10000, 'useMarket': True,
    }


PRESETS = [
    {'id': 'gd', 'name': 'Gia đình giảm cân', 'note': '2 người, 3 ngày, dị ứng hải sản', 'input': {}},
    {'id': 'sv', 'name': 'Sinh viên ở trọ', 'note': '1 người, 7 ngày, 2 bữa/ngày',
     'input': {'budget': 300000, 'days': 7, 'meals': 2, 'allergies': [], 'members': [M('Minh', 'nam', 20, 170, 62, 'vua', 'normal')]}},
    {'id': 'chay', 'name': 'Thuần chay, tăng cân', 'note': '1 người, 5 ngày, có bữa phụ',
     'input': {'budget': 350000, 'days': 5, 'meals': 3, 'snack': True, 'allergies': [], 'style': 'thuanchay',
               'members': [M('Tuấn', 'nam', 22, 172, 52, 'vua', 'gain')]}},
    {'id': 'thieu', 'name': 'Ngân sách không đủ', 'note': '2 người, 5 ngày, 150.000đ', 'input': {'budget': 150000, 'days': 5, 'meals': 3}},
    {'id': 'tuchoi', 'name': 'Trường hợp bị từ chối', 'note': '2 người, có người đang mang thai',
     'input': {'members': [M('Vợ', 'nu', 29, 157, 58, 'it', 'normal', preg=True), M('Chồng', 'nam', 31, 170, 66, 'nhe', 'normal')]}},
]
PRESET_BY_ID = {p['id']: p for p in PRESETS}


def sync(inp):
    """Số người, chế độ chung và hồ sơ đại diện luôn suy ra từ danh sách thành viên."""
    inp['people'] = len(inp['members'])
    inp['goal'] = group_goal(inp['members'])
    inp['profile'] = inp['members'][0]
    return inp


def preset_input(preset_id, today):
    b = base_input(today)
    p = PRESET_BY_ID.get(preset_id) or PRESETS[0]
    b.update(copy.deepcopy(p['input']))
    return sync(b)


def new_member(i):
    base = [('nu', 30, 156, 52), ('nam', 32, 168, 63)][i % 2]
    return M('', base[0], base[1], base[2], base[3], 'nhe', 'normal')


# ------------------------------------------------------------------ đọc form
def _num(v, default):
    try:
        return float(str(v).replace('.', '').replace(',', '.').strip())
    except (TypeError, ValueError):
        return default


def _int(v, default):
    n = _num(v, None)
    return default if n is None else int(round(n))


def parse_form(post):
    """Đọc dữ liệu form (QueryDict) thành dict thô. Thành viên đặt tên m<chỉ_số>_<trường>, danh sách chỉ số ở `members`."""
    members = []
    for idx in post.getlist('members'):
        g = lambda k, d='': post.get(f'm{idx}_{k}', d)  # noqa: E731
        members.append({
            'name': g('name'), 'sex': g('sex', 'nam'), 'age': g('age', 30), 'height': g('height', 165), 'weight': g('weight', 60),
            'activity': g('activity', 'nhe'), 'goal': g('goal', 'normal'),
            'preg': bool(post.get(f'm{idx}_preg')), 'breast': bool(post.get(f'm{idx}_breast')),
            'chronic': bool(post.get(f'm{idx}_chronic')), 'severe': bool(post.get(f'm{idx}_severe')),
        })
    prefs = {}
    for k in post:
        if k.startswith('pref_') and post.get(k) in ('like', 'dislike'):
            prefs[k[5:]] = post.get(k)
    return {
        'budget': post.get('budget'), 'days': post.get('days'), 'meals': post.get('meals'), 'snack': bool(post.get('snack')),
        'region': post.get('region'), 'start': post.get('start'), 'members': members,
        'allergies': post.getlist('allergies'), 'strict': bool(post.get('strict')), 'style': post.get('style'),
        'prefs': prefs, 'tolerance': post.get('tolerance'), 'useMarket': bool(post.get('useMarket')),
    }


def normalize(raw, cat, limits, today):
    """Làm sạch đầu vào như app.js (budget 0–1e9, ngày 1–14, tuổi 1–100...) và đối chiếu hạn mức gói.

    Trả về (input, hits). `hits` là các giới hạn của gói bị vượt, ví dụ số ngày hay số thành viên.
    """
    hits = []
    members = []
    for i, m in enumerate(raw.get('members') or []):
        members.append(M(
            (m.get('name') or '').strip()[:40], m.get('sex') if m.get('sex') in SEX else 'nam',
            max(1, min(100, _int(m.get('age'), 30))), max(100, min(220, _int(m.get('height'), 165))),
            max(20, min(200, _int(m.get('weight'), 60))),
            m.get('activity') if m.get('activity') in {a['id'] for a in cat.activity} else 'nhe',
            m.get('goal') if m.get('goal') in GOAL else 'normal',
            preg=bool(m.get('preg')), breast=bool(m.get('breast')), chronic=bool(m.get('chronic')), severe=bool(m.get('severe'))))
    if not members:
        members = [new_member(0)]
    if len(members) > 10:
        members = members[:10]
    days = max(1, min(14, _int(raw.get('days'), 3)))
    if len(members) > limits['max_members']:
        hits.append({'what': 'members', 'have': len(members), 'allowed': limits['max_members'],
                     'text': f'Gói hiện tại cho tối đa {limits["max_members"]} thành viên mỗi hộ (bạn nhập {len(members)}).'})
    if days > limits['max_days']:
        hits.append({'what': 'days', 'have': days, 'allowed': limits['max_days'],
                     'text': f'Gói hiện tại lập tối đa {limits["max_days"]} ngày mỗi thực đơn (bạn chọn {days}).'})
    region_ids = {r['id'] for r in cat.regions}
    start = raw.get('start')
    try:
        start = date.fromisoformat(str(start)).isoformat()
    except ValueError:
        start = (today + timedelta(days=1)).isoformat()
    style = raw.get('style') if raw.get('style') in STYLE else 'man'
    allergy_ids = {a['id'] for a in cat.allergens}
    prefs = {k: v for k, v in (raw.get('prefs') or {}).items() if k in cat.dish and v in ('like', 'dislike')}
    meals = _int(raw.get('meals'), 3)
    inp = {
        'budget': max(0, min(10 ** 9, _int(raw.get('budget'), 400000))), 'days': days, 'meals': meals if meals in (1, 2, 3) else 3,
        'snack': bool(raw.get('snack')), 'region': raw.get('region') if raw.get('region') in region_ids else 'hcm', 'start': start,
        'members': members, 'allergies': [a for a in (raw.get('allergies') or []) if a in allergy_ids],
        'strict': bool(raw.get('strict')), 'style': style, 'prefs': prefs,
        'tolerance': max(0, min(10 ** 7, _int(raw.get('tolerance'), 0))), 'useMarket': bool(raw.get('useMarket')),
    }
    return sync(inp), hits
