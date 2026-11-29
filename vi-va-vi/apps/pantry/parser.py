"""Hiểu câu gõ tự do kiểu "6 quả trứng, 300g thịt ba rọi, 1 bó rau muống, nửa ký cà chua" thành nguyên liệu + số lượng.

Đây là bộ nhận diện bằng từ điển và luật (chạy không cần mạng). Khi có AI, phần câu không nhận ra được gửi cho mô hình
ngôn ngữ hiểu giúp (xem apps/ai/services.py); kết quả AI vẫn phải khớp danh mục nguyên liệu mới được nhận.
"""
import re
import unicodedata

from apps.web.fmt import js_round

ALIAS = {
    'thit_ba_roi': ['ba rọi', 'thịt ba chỉ', 'ba chỉ'], 'thit_nac_vai': ['thịt nạc vai', 'nạc vai', 'thịt nạc', 'thịt heo', 'thịt lợn', 'thịt*'],
    'thit_xay': ['thịt xay', 'thịt bằm', 'thịt băm'], 'suon_non': ['sườn non', 'sườn heo', 'sườn'], 'uc_ga': ['ức gà', 'gà phi lê'],
    'dui_ga': ['đùi gà', 'cánh gà', 'gà*'], 'thit_bo': ['thịt bò', 'thăn bò', 'bò'], 'ca_basa': ['cá basa', 'cá ba sa', 'basa'], 'ca_nuc': ['cá nục'],
    'ca_ro_phi': ['cá rô phi', 'rô phi', 'cá rô', 'cá*'], 'tom_the': ['tôm thẻ', 'tôm'], 'muc': ['mực ống', 'mực'],
    'trung_ga': ['trứng gà', 'trứng', 'hột gà'], 'dau_hu': ['đậu hũ', 'đậu phụ', 'đậu hủ', 'tàu hũ', 'đậu khuôn'], 'gao': ['gạo tẻ', 'gạo trắng', 'gạo'],
    'gao_lut': ['gạo lứt'], 'nep': ['gạo nếp', 'nếp'], 'bun': ['bún'], 'banh_pho': ['bánh phở', 'phở'], 'mi_trung': ['mì trứng', 'mì gói*', 'mì*', 'mỳ*'],
    'banh_mi': ['bánh mì', 'bánh mỳ'], 'yen_mach': ['yến mạch'], 'khoai_lang': ['khoai lang'], 'rau_muong': ['rau muống'], 'cai_ngot': ['cải ngọt', 'rau cải*'],
    'rau_ngot': ['rau ngót'], 'cai_thao': ['cải thảo'], 'bap_cai': ['bắp cải', 'cải bắp'], 'bong_cai': ['bông cải', 'súp lơ'], 'bi_do': ['bí đỏ', 'bí ngô'],
    'bi_xanh': ['bí xanh', 'bí đao'], 'muop': ['mướp'], 'su_su': ['su su'], 'ca_rot': ['cà rốt'], 'khoai_tay': ['khoai tây'], 'ca_chua': ['cà chua'],
    'dua_leo': ['dưa leo', 'dưa chuột'], 'dau_que': ['đậu que', 'đậu cô ve', 'đỗ que'], 'gia_do': ['giá đỗ', 'giá đậu', 'giá*'], 'nam_rom': ['nấm rơm', 'nấm*'],
    'chuoi': ['chuối'], 'cam': ['cam'], 'du_du': ['đu đủ'], 'dua_hau': ['dưa hấu'], 'sua_tuoi': ['sữa tươi', 'sữa*'], 'sua_chua': ['sữa chua', 'da ua'],
    'sua_dau_nanh': ['sữa đậu nành'], 'dau_phong': ['đậu phộng', 'lạc'], 'hat_dieu': ['hạt điều'], 'dau_xanh': ['đậu xanh'], 'me': ['mè', 'vừng'],
    'dau_an': ['dầu ăn', 'dầu*'], 'nuoc_mam': ['nước mắm', 'mắm*'], 'nuoc_tuong': ['nước tương', 'xì dầu'], 'dau_hao': ['dầu hào'], 'duong': ['đường'],
    'muoi': ['muối'], 'tieu': ['tiêu', 'hạt tiêu'], 'toi': ['tỏi'], 'hanh_la': ['hành lá', 'hành*'], 'sa': ['sả'], 'gung': ['gừng'],
}
NUMW = {'mot': 1, 'hai': 2, 'ba': 3, 'bon': 4, 'tu': 4, 'nam': 5, 'sau': 6, 'bay': 7, 'tam': 8, 'chin': 9, 'muoi': 10, 'nua': 0.5}
# (các từ đã bỏ dấu, loại: m = khối lượng, v = thể tích, n = bội số, p = cái/quả/bó, c = gói/chai/hộp, hệ số)
UNITS = [
    (['kg', 'ky', 'ki', 'kilo', 'can'], 'm', 1000), (['lang'], 'm', 100), (['g', 'gr', 'gam', 'gram'], 'm', 1),
    (['lit', 'l'], 'v', 1000), (['ml'], 'v', 1), (['chuc'], 'n', 10), (['vi'], 'n', 10),
    (['qua', 'trai', 'mieng', 'o', 'cai', 'con', 'cu', 'bo', 'cay', 'nhanh', 'tep', 'bia', 'mo'], 'p', 1),
    (['hop', 'chai', 'goi', 'bich', 'tui', 'lon', 'bao', 'hu', 'khay'], 'c', 1),
]
# Khối lượng ước tính cho 1 quả, 1 bó, 1 con... (g); không có thì dùng quy cách bán
PIECE = {'rau_muong': 300, 'cai_ngot': 300, 'rau_ngot': 200, 'hanh_la': 50, 'sa': 25, 'toi': 40, 'gung': 50, 'ca_rot': 150, 'khoai_tay': 150,
         'khoai_lang': 250, 'ca_chua': 120, 'dua_leo': 200, 'bi_do': 1500, 'bi_xanh': 1500, 'su_su': 300, 'bap_cai': 1000, 'cai_thao': 1000,
         'bong_cai': 400, 'muop': 300, 'du_du': 1000, 'dua_hau': 2500, 'uc_ga': 250, 'dui_ga': 250, 'ca_basa': 500, 'ca_nuc': 150,
         'ca_ro_phi': 500, 'tom_the': 25, 'muc': 150, 'nam_rom': 200, 'gia_do': 200}


def strip(s):
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if not ('̀' <= c <= 'ͯ'))
    return s.replace('đ', 'd').replace('Đ', 'D')


def is_letter(ch):
    return bool(ch) and ch.lower() != ch.upper()


class Parser:
    def __init__(self, catalog):
        self.cat = catalog
        out = [(i['name'].lower(), i['id'], False) for i in catalog.ing.values()]
        for id, lst in ALIAS.items():
            if id in catalog.ing:
                for a in lst:
                    out.append((a.replace('*', ''), id, a.endswith('*')))
        rows = [{'a': unicodedata.normalize('NFC', a), 's': strip(a), 'id': id, 'g': g} for a, id, g in out]
        self.alias_list = sorted(rows, key=lambda x: -len(x['a']))

    def find_alias(self, seg):
        low = seg.lower()
        st = strip(low)
        for txt, key in ((low, 'a'), (st, 's')):
            for x in self.alias_list:
                w = x[key]
                i = txt.find(w)
                while i >= 0:
                    before = txt[i - 1] if i > 0 else ''
                    after = txt[i + len(w)] if i + len(w) < len(txt) else ''
                    if not is_letter(before) and not is_letter(after):
                        return {**x, 'at': i, 'len': len(w)}
                    i = txt.find(w, i + 1)
        return None

    @staticmethod
    def parse_qty(rest):
        t = re.sub(r'(\d)([a-z])', r'\1 \2', strip(rest.lower()))
        n, unit, half = None, None, False
        for tk in [x for x in re.split(r'[^a-z0-9./]+', t) if x]:
            if n is None and re.fullmatch(r'\d+(\.\d+)?', tk):
                n = float(tk)
                continue
            if n is None and re.fullmatch(r'\d+/\d+', tk):
                a, b = (float(x) for x in tk.split('/'))
                if b:
                    n = a / b
                continue
            if tk == 'ruoi':
                half = True
                continue
            if n is None and tk in NUMW:
                n = NUMW[tk]
                continue
            if not unit:
                for u in UNITS:
                    if tk in u[0]:
                        unit = u
                        break
        return n, unit, half

    def to_base(self, id, n, unit, half):
        ing = self.cat.ing[id]
        count = ing['u'] not in ('g', 'ml')
        v = (1 if n is None else n) + (0.5 if half else 0)
        per = PIECE.get(id) or ing['step']
        est = n is None
        if not unit:
            if count:
                q = v
            elif n is not None and n >= 20:
                q = v            # "300 thịt" hiểu là 300 g
            else:
                q, est = v * per, True
        else:
            _words, kind, f = unit
            if count:
                if kind in ('m', 'v'):
                    q, est = v * f / ing['grams'], True
                else:
                    q = v * (f if kind == 'n' else 1)
            elif kind in ('m', 'v'):
                q = v * f
            elif kind == 'n':
                q, est = v * f * per, True
            elif kind == 'c':
                q, est = v * ing['step'], True
            else:
                q, est = v * per, True
        return js_round(q * 10) / 10, est

    def parse(self, text):
        text = unicodedata.normalize('NFC', text or '')
        text = re.sub(r'(\d),(\d)', r'\1.\2', text)
        segs = [s.strip() for s in re.split(r'[,;\n+]|\s+và\s+|\s+va\s+', text, flags=re.I) if s and s.strip()]
        items, unknown = {}, []
        for sg in segs:
            al = self.find_alias(sg)
            if not al:
                unknown.append(sg)
                continue
            low = sg.lower()
            n, unit, half = self.parse_qty(low[:al['at']] + ' ' + low[al['at'] + al['len']:])
            q, est = self.to_base(al['id'], n, unit, half)
            if not q > 0:
                unknown.append(sg)
                continue
            it = items.setdefault(al['id'], {'id': al['id'], 'q': 0, 'est': False, 'guess': False, 'src': []})
            it['q'] = js_round((it['q'] + q) * 10) / 10
            it['est'] = it['est'] or est
            it['guess'] = it['guess'] or al['g']
            it['src'].append(sg)
        return {'items': list(items.values()), 'unknown': unknown}
