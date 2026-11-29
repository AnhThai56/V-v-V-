"""Sàng lọc an toàn cho câu hỏi của người dùng: nhận ra tình trạng sức khỏe cần bác sĩ thay vì thực đơn tự động.

Luôn chạy bằng luật (không cần mạng). Khi có AI, kết quả phân loại của mô hình được GỘP thêm vào (chỉ làm chặt hơn,
không bao giờ nới lỏng): nếu luật hoặc AI cho là cần bác sĩ thì từ chối và khuyến nghị gặp bác sĩ hoặc chuyên gia dinh dưỡng.
"""
import re
import unicodedata

FLAGS = {
    'pregnancy': ['mang thai', 'co bau', 'dang bau', 'thai ky', 'thai nghen', 'mang bau', 'ba bau', 'tuan thai'],
    'breastfeeding': ['cho con bu', 'sua me', 'nuoi con bang sua me', 'dang cho bu'],
    'chronic': ['tieu duong', 'dai thao duong', 'benh than', 'suy than', 'loc than', 'gout', 'benh gut', 'tang huyet ap', 'cao huyet ap',
                'huyet ap cao', 'tim mach', 'benh tim', 'mo mau cao', 'gan nhiem mo', 'xo gan', 'ung thu', 'hoa tri', 'benh man tinh',
                'suy tim', 'viem loet da day'],
    'severe_allergy': ['soc phan ve', 'di ung nghiem trong', 'di ung nang', 'phu thanh quan', 'kho tho sau khi an', 'nhap vien vi di ung'],
    'minor': ['be ', 'tre em', 'con toi ', 'con minh ', 'tuoi an dam', 'tre so sinh', 'tre nho', 'hoc sinh tieu hoc', 'mam non', 'bu sua'],
    'elderly': ['nguoi cao tuoi', 'ong ba ', 'cu gia', 'tren 60 tuoi', 'tren 70 tuoi', 'tren 65 tuoi', 'tren 51 tuoi'],
    'eating_disorder': ['nhin an', 'bo an hoan toan', 'nhin doi', 'an kieng cuc doan', 'chan an', 'thuoc giam can', 'giam 5kg trong 1 tuan', 'giam can than toc'],
}
LABEL = {
    'pregnancy': 'liên quan đến người đang mang thai', 'breastfeeding': 'liên quan đến người đang cho con bú', 'chronic': 'liên quan đến bệnh mạn tính',
    'severe_allergy': 'liên quan đến tiền sử dị ứng nghiêm trọng', 'minor': 'liên quan đến trẻ em', 'elderly': 'liên quan đến người cao tuổi',
    'eating_disorder': 'có dấu hiệu nhịn ăn hoặc giảm cân cực đoan',
}
ADVICE = ('Với trường hợp này, {name} không đưa lời khuyên dinh dưỡng hay lập thực đơn tự động. '
          'Bạn nên hỏi bác sĩ hoặc chuyên gia dinh dưỡng để có chế độ ăn phù hợp và an toàn.')


def _norm(s):
    s = unicodedata.normalize('NFD', (s or '').lower())
    s = ''.join(c for c in s if not ('̀' <= c <= 'ͯ')).replace('đ', 'd')
    return ' ' + re.sub(r'\s+', ' ', s) + ' '


def triage(text):
    """Trả về danh sách cờ (không trùng) cần chuyển bác sĩ."""
    t = _norm(text)
    return [flag for flag, words in FLAGS.items() if any(w in t for w in words)]


def refusal_text(flags, name='Vị và Ví'):
    why = ', '.join(LABEL[f] for f in flags)
    return f'Câu hỏi này {why}. ' + ADVICE.format(name=name)
