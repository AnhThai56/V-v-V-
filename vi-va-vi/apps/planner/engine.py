"""Bộ máy lập thực đơn: chuyển nguyên văn thuật toán từ engine.js (bản demo) sang Python.

Quy trình: 0 nhận đầu vào → 1 kiểm tra tủ lạnh → 2 lọc dị ứng/kiểu ăn → 3 kiểm tra ngân sách
→ 4 đề xuất và tối ưu thực đơn → 5 tổng kết tài chính.

AI KHÔNG tính gì ở đây. Cùng đầu vào, cùng hạt giống (seed), cùng ngày thì luôn ra cùng thực đơn.

Giữ đúng hành vi số học của JavaScript để bài test đối chiếu khớp từng con số:
  - Math.round là làm tròn nửa lên  →  js_round(x) = floor(x + 0.5)  (round() của Python làm tròn về số chẵn)
  - cộng dồn số thực từng phần tử, từ trái sang phải  →  không dùng sum() (Python 3.12+ cộng bù sai số)
  - bộ sinh số ngẫu nhiên mulberry32, thứ tự gọi và số lần gọi giống hệt
Ngày dùng datetime.date; "hôm nay" được truyền vào tường minh để kết quả tái lập được.
"""
import math
from datetime import date, timedelta

# --------------------------------------------------------------------------- tiện ích số


def js_round(x):
    return math.floor(x + 0.5)


def clamp(v, a, b):
    return max(a, min(b, v))


def r025(v):
    return js_round(v * 4) / 4


def acc(values):
    """Cộng dồn từ trái sang phải, bắt đầu từ 0 (giống Array.reduce((a, b) => a + b, 0))."""
    t = 0
    for v in values:
        t = t + v
    return t


def mulberry32(seed):
    state = [seed & 0xFFFFFFFF]

    def rng():
        a = (state[0] + 0x6D2B79F5) & 0xFFFFFFFF
        state[0] = a
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = (((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF)) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    return rng


def hash01(s):
    """FNV-1a 32 bit trên các đơn vị mã UTF-16, giống hash01 trong data.js."""
    h = 2166136261
    b = s.encode('utf-16-le')
    for i in range(0, len(b), 2):
        h ^= b[i] | (b[i + 1] << 8)
        h = (h * 16777619) & 0xFFFFFFFF
    return (h % 10000) / 10000


NK = ('k', 'p', 'f', 'c', 'fb')
ZERO = {'k': 0, 'p': 0, 'f': 0, 'c': 0, 'fb': 0}


def add_n(a, b, s=1):
    return {k: a[k] + b[k] * s for k in NK}


def scale_n(a, s):
    return add_n(ZERO, a, s)


# --------------------------------------------------------------------------- nhu cầu năng lượng (Mifflin-St Jeor)

GOALS = {
    'normal': {'label': 'Bình thường', 'adj': 0, 'ratio': {'p': 0.15, 'f': 0.25, 'c': 0.60}},
    'lose': {'label': 'Cần giảm cân', 'adj': -500, 'ratio': {'p': 0.25, 'f': 0.25, 'c': 0.50}},
    'gain': {'label': 'Cần tăng cân', 'adj': 400, 'ratio': {'p': 0.20, 'f': 0.25, 'c': 0.55}},
}
AGE_MIN, AGE_MAX = 18, 50


def bmi(weight, height):
    h = height / 100
    return weight / (h * h)


def bmi_class(b):
    """Ngưỡng BMI cho người châu Á (WHO Western Pacific, 2000)."""
    if b < 18.5:
        return {'id': 'thieu', 'label': 'Thiếu cân', 'goal': 'gain'}
    if b < 23:
        return {'id': 'bt', 'label': 'Bình thường', 'goal': 'normal'}
    if b < 25:
        return {'id': 'thua', 'label': 'Thừa cân', 'goal': 'lose'}
    return {'id': 'beo', 'label': 'Béo phì', 'goal': 'lose'}


def bmr(p):
    return 10 * p['weight'] + 6.25 * p['height'] - 5 * p['age'] + (5 if p.get('sex') == 'nam' else -161)


def group_goal(members):
    """Chế độ chung của cả nhà = chế độ nhiều người theo nhất (hòa thì "bình thường")."""
    cnt = {}
    for m in members:
        cnt[m.get('goal')] = cnt.get(m.get('goal'), 0) + 1
    top = sorted(cnt.items(), key=lambda kv: -kv[1])   # sắp ổn định giống JS
    if not top:
        return 'normal'
    if len(top) > 1 and top[0][1] == top[1][1]:
        return 'normal'
    return top[0][0]


def eligibility(inp):
    """Các trường hợp hệ thống từ chối lập thực đơn (tuổi, thai kỳ, cho con bú, bệnh mạn tính, dị ứng nặng)."""
    out = []
    for i, m in enumerate(inp.get('members') or []):
        who = (m.get('name') or '').strip() or f'Người {i + 1}'
        age = m.get('age')
        if age is not None and (age < AGE_MIN or age > AGE_MAX):
            out.append({'kind': 'age', 'who': who, 'text': f'{who} {age} tuổi, ngoài độ tuổi {AGE_MIN}–{AGE_MAX} mà dữ liệu dinh dưỡng hiện tại hỗ trợ.'})
        if m.get('sex') == 'nu' and m.get('preg'):
            out.append({'kind': 'med', 'who': who, 'text': f'{who} đang mang thai.'})
        if m.get('sex') == 'nu' and m.get('breast'):
            out.append({'kind': 'med', 'who': who, 'text': f'{who} đang cho con bú.'})
        if m.get('chronic'):
            out.append({'kind': 'med', 'who': who, 'text': f'{who} có bệnh mạn tính (ví dụ đái tháo đường, bệnh thận).'})
        if m.get('severe'):
            out.append({'kind': 'med', 'who': who, 'text': f'{who} có tiền sử dị ứng nghiêm trọng.'})
    return out


def style_ok(kind, style):
    if style == 'man':
        return True
    if style == 'chay':
        return kind in ('chay', 'trung', 'sua')
    return kind == 'chay'


# --------------------------------------------------------------------------- ngữ cảnh


class Pricer:
    def __init__(self, unit, pack, sup, mk, reg):
        self._unit, self._pack, self._sup, self.mk, self.reg = unit, pack, sup, mk, reg

    def unit(self, id):
        return self._unit[id]

    def pack(self, id):
        return self._pack[id]

    def sup(self, id):
        return self._sup[id]


class Ctx:
    """Ngữ cảnh của một lần lập thực đơn (không lưu được vào JSON, dựng lại từ đầu vào khi cần)."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


class Engine:
    def __init__(self, catalog):
        self.cat = catalog
        self._n_cache = {}

    # ----------------------------------------------------------------- nhu cầu
    def targets(self, profile, goal):
        b = bmr(profile)
        act = next((a for a in self.cat.activity if a['id'] == profile.get('activity')), self.cat.activity[1])
        tdee = b * act['f']
        g = GOALS.get(goal) or GOALS['normal']
        floor = 1500 if profile.get('sex') == 'nam' else 1200
        kcal = tdee + g['adj']
        floor_applied = goal == 'lose' and kcal < floor
        if goal == 'lose':
            kcal = max(kcal, floor)
        kcal = js_round(kcal / 10) * 10
        return {
            'bmr': js_round(b), 'tdee': js_round(tdee), 'actF': act['f'], 'kcal': kcal, 'floorApplied': floor_applied,
            'p': kcal * g['ratio']['p'] / 4, 'f': kcal * g['ratio']['f'] / 9, 'c': kcal * g['ratio']['c'] / 4,
            'fib': 20, 'ratio': g['ratio'],
        }

    def group_targets(self, members):
        per = [self.targets(m, m.get('goal')) for m in members]
        n = len(per) or 1

        def avg(k):
            return acc(t[k] for t in per) / n

        p, f, c = avg('p'), avg('f'), avg('c')
        e_t = (p * 4 + f * 9 + c * 4) or 1
        k_avg = avg('kcal')
        return {
            'bmr': js_round(avg('bmr')), 'tdee': js_round(avg('tdee')), 'actF': avg('actF'), 'kcal': js_round(k_avg / 10) * 10,
            'floorApplied': any(t['floorApplied'] for t in per), 'p': p, 'f': f, 'c': c, 'fib': 20,
            'ratio': {'p': p * 4 / e_t, 'f': f * 9 / e_t, 'c': c * 4 / e_t},
            'per': per, 'share': [t['kcal'] / k_avg for t in per],
        }

    # ----------------------------------------------------------------- giá
    def pricer(self, inp):
        cat = self.cat
        reg = next((r for r in cat.regions if r['id'] == inp.get('region')), cat.regions[0])
        mk = {}
        if inp.get('useMarket'):
            for n in cat.news:
                if n.get('pct'):
                    for id in n['ids']:
                        mk[id] = (mk.get(id) or 1) * (1 + n['pct'] / 100)
        unit, pack, sup = {}, {}, {}
        for ing in cat.ing.values():
            mul = reg['mul'] * (mk.get(ing['id']) or 1)
            ps = [(k, v * mul) for k, v in ing['prices'].items()]
            avg = acc(v for _, v in ps) / len(ps)
            pack[ing['id']] = avg
            unit[ing['id']] = avg / ing['pricePer']
            best = ps[0]
            for cand in ps[1:]:
                if cand[1] < best[1]:
                    best = cand
            sup[ing['id']] = {'id': best[0], 'price': best[1], 'all': dict(ps)}
        return Pricer(unit, pack, sup, mk, reg)

    # ----------------------------------------------------------------- tủ lạnh
    DEFAULT_LOC = {
        'rau_la': 'mat', 'cu_qua': 'kho', 'qua_mem': 'kho', 'thit': 'mat', 'thit_xay': 'mat', 'ca': 'mat', 'haisan': 'mat',
        'trung': 'mat', 'dau_hu': 'mat', 'nam': 'mat', 'sua': 'mat', 'sua_chua': 'mat', 'tb_tuoi': 'mat', 'banh_mi': 'kho',
        'kho': 'kho', 'gia_vi': 'kho', 'rau_gv': 'mat', 'trai_cay': 'kho',
    }

    def locs_for(self, ing_id):
        st = self.cat.storage[self.cat.ing[ing_id]['store']]
        return [l for l in ('kho', 'mat', 'dong') if st.get(l) is not None]

    def default_loc(self, ing_id):
        return self.DEFAULT_LOC.get(self.cat.ing[ing_id]['store']) or self.locs_for(ing_id)[0]

    def shelf_days(self, ing_id, loc):
        st = self.cat.storage[self.cat.ing[ing_id]['store']]
        for key in (loc, 'mat', 'kho', 'dong'):
            if st.get(key) is not None:
                return st[key]
        return None

    @staticmethod
    def to_day(v):
        return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])

    def expiry(self, item):
        return self.to_day(item['added']) + timedelta(days=self.shelf_days(item['ing'], item['loc']))

    def days_left(self, item, today):
        return (self.expiry(item) - today).days

    def fridge_status(self, item, today):
        left = self.days_left(item, today)
        if left < 0:
            return {'id': 'het', 'label': 'Quá hạn', 'left': left}
        if left <= 1:
            return {'id': 'gap', 'label': 'Hết hạn hôm nay' if left == 0 else 'Dùng ngay', 'left': left}
        if left <= 3:
            return {'id': 'som', 'label': 'Dùng sớm', 'left': left}
        return {'id': 'tot', 'label': 'Còn tốt', 'left': left}

    def stock_from_fridge(self, fridge, today):
        stock, urgent = {}, {}
        for it in fridge:
            if it['ing'] not in self.cat.ing:
                continue
            left = self.days_left(it, today)
            if left < 0:
                continue
            stock[it['ing']] = stock.get(it['ing'], 0) + float(it.get('qty') or 0)
            urgent[it['ing']] = min(urgent[it['ing']] if it['ing'] in urgent else 99, left)
        return stock, urgent

    # ----------------------------------------------------------------- lọc món
    def filter_dishes(self, inp):
        cat = self.cat
        al = set(inp.get('allergies') or [])
        style = inp.get('style') or 'man'
        prefs = inp.get('prefs') or {}
        allowed = {'tb': [], 'man': [], 'rau': [], 'sang': [], 'nhe': []}
        removed, risk = [], {}
        for d in cat.dishes:
            reasons, mays = [], []
            for id, _q in d['items']:
                ing = cat.ing[id]
                for a in ing['al']:
                    if a in al:
                        reasons.append({'type': 'al', 'a': a, 'ing': id, 'hidden': ing['hidden']})
                for a in ing['may']:
                    if a in al:
                        mays.append({'a': a, 'ing': id})
            if inp.get('strict'):
                for m in mays:
                    reasons.append({'type': 'cross', 'a': m['a'], 'ing': m['ing']})
            bad = [x[0] for x in d['items'] if not style_ok(cat.ing[x[0]]['kind'], style)]
            if bad:
                reasons.append({'type': 'style', 'ings': bad})
            if prefs.get(d['id']) == 'dislike':
                reasons.append({'type': 'dislike'})
            if reasons:
                removed.append({'d': d, 'reasons': reasons})
            else:
                allowed[d['grp']].append(d)
                if mays:
                    risk[d['id']] = mays
        return {'allowed': allowed, 'removed': removed, 'risk': risk}

    # ----------------------------------------------------------------- dinh dưỡng và chi phí món
    def dish_n(self, d):
        if d['id'] in self._n_cache:
            return self._n_cache[d['id']]
        n = dict(ZERO)
        for id, q in d['items']:
            ing = self.cat.ing[id]
            g = q * ing['grams']
            for k in NK:
                n[k] += ing['n'][k] * g / 100
        self._n_cache[d['id']] = n
        return n

    def cost_of(self, d, s, P, stock, unit):
        cost = free = 0
        for id, q in d['items']:
            need = q * s * P
            have = stock.get(id, 0)
            use = min(have, need)
            cost += (need - use) * unit(id)
            free += use * unit(id)
        return cost, free

    def commit(self, d, s, P, stock, unit):
        cost = free = 0
        for id, q in d['items']:
            need = q * s * P
            have = stock.get(id, 0)
            use = min(have, need)
            cost += (need - use) * unit(id)
            free += use * unit(id)
            stock[id] = have - use
        return cost, free

    # ----------------------------------------------------------------- ngữ cảnh
    @staticmethod
    def meal_shares(meals, snack):
        if meals >= 3:
            s = {'sang': 0.25, 'trua': 0.375, 'toi': 0.375}
        elif meals == 2:
            s = {'trua': 0.4, 'toi': 0.4}
        else:
            s = {'toi': 0.45}
        if snack:
            if meals >= 3:
                for k in list(s):
                    s[k] *= 0.9
            s['nhe'] = 0.1
        return s

    def build_ctx(self, inp, fridge, today):
        members = inp.get('members')
        if inp.get('targets'):
            # Bếp ăn tập thể: mức năng lượng mỗi suất do bếp trưởng/chuyên gia dinh dưỡng đặt, không tính Mifflin cá nhân
            T = inp['targets']
        else:
            T = self.group_targets(members) if members else self.targets(inp['profile'], inp['goal'])
        pr = self.pricer(inp)
        F = self.filter_dishes(inp)
        stock, urgent = self.stock_from_fridge(fridge, today)
        meals = int(inp['meals'])
        shares = self.meal_shares(meals, inp.get('snack'))
        order = ['sang', 'trua', 'toi'] if meals >= 3 else ['trua', 'toi'] if meals == 2 else ['toi']
        if inp.get('snack'):
            order.insert(order.index('toi'), 'nhe')
        coverage = acc(shares.values())
        start = date.fromisoformat(inp['start']) if inp.get('start') else today + timedelta(days=1)
        return Ctx(input=inp, T=T, pr=pr, F=F, stock=stock, urgent=urgent, shares=shares, order=order,
                   coverage=coverage, today=today, start=start)

    # ----------------------------------------------------------------- chấm điểm
    KEY_SHARED = ('trung_ga', 'dau_hu', 'thit_xay', 'ca_chua')

    def shared_key(self, a, b):
        ids = {x[0] for x in a['items']}
        return any(id in self.KEY_SHARED and id in ids for id, _q in b['items'])

    @staticmethod
    def var_pen(id, env, role):
        u = env['used'].get(id)
        if not u:
            return 0
        if role == 'tb' and id == 'com_trang':
            return 0
        dd = env['day'] - u[-1]['day']
        p = 0
        if dd == 0:
            p += 0.6 if role == 'tb' else 3.5
        elif dd == 1:
            p += 0.3 if role == 'tb' else 2.0
        elif dd == 2:
            p += 0.8
        return p + 0.3 * len(u)

    def fridge_bonus(self, d, env, ctx):
        tot = free = 0
        urg = 0
        for id, q in d['items']:
            v = q * ctx.pr.unit(id)
            tot += v
            if env['stock'].get(id, 0) > 0:
                free += v
                u = ctx.urgent.get(id)
                if u is not None and u <= 2 and self.cat.ing[id]['cat'] != 'giavi':
                    urg += 1
        return (free / tot if tot else 0) + 0.7 * min(urg, 2)

    @staticmethod
    def cost_pen(cost, target, mode):
        t = max(target, 2500)
        over = max(0, cost - t) / t
        if mode == 'tight':
            return 4 * over + 1.0 * cost / t
        return 2.2 * over + 0.35 * cost / t

    @staticmethod
    def nut_pen(n, env):
        p = 1.6 * abs(n['k'] - env['kT']) / env['kT']
        p += 1.8 * max(0, env['pT'] - n['p']) / env['pT']
        p += 0.8 * max(0, n['f'] - env['fT']) / env['fT']
        p -= 0.6 * min(1, n['fb'] / env['fbT'])
        return p

    @staticmethod
    def starch_pref(t, goal, env):
        v = 0
        if t['id'] == 'com_trang':
            v += 0.3 if goal == 'lose' else 1.0
        if goal == 'lose' and t['id'] == 'com_gao_lut':
            v += 0.9
        if goal == 'lose' and t['id'] == 'khoai_lang_luoc':
            v += 0.4
        if t['id'] == 'bun_tuoi':
            v -= 0.3
        if env['lastTb'] == t['id'] and t['id'] != 'com_trang':
            v -= 0.8
        return v

    @staticmethod
    def like_of(ctx, id):
        return 1 if (ctx.input.get('prefs') or {}).get(id) == 'like' else 0

    def single_scale(self, grp, d, kT):
        if grp != 'sang':
            return 1
        return clamp(r025(kT / self.dish_n(d)['k']), 0.75, 1.5)

    def pick_combo(self, ctx, env):
        A = ctx.F['allowed']
        P = ctx.input['people']
        unit = ctx.pr.unit
        goal = ctx.input.get('goal')
        if not A['man'] or not A['rau'] or not A['tb']:
            return None

        def pre(d):
            return {'cost': self.cost_of(d, 1, P, env['stock'], unit)[0] / P,
                    'fb': 0 if env['mode'] == 'min' else self.fridge_bonus(d, env, ctx)}

        cm = {d['id']: pre(d) for d in A['man']}
        cr = {d['id']: pre(d) for d in A['rau']}
        ct = {d['id']: pre(d) for d in A['tb']}
        best = None
        rng = env['rng']
        minmode = env['mode'] == 'min'
        for m in A['man']:
            m_pen = 0 if minmode else self.var_pen(m['id'], env, 'man') + (1.0 if (env['lastSrc'] and m['src'] == env['lastSrc']) else 0)
            for r in A['rau']:
                base = add_n(self.dish_n(m), self.dish_n(r))
                if minmode:
                    pair_pen = 0
                else:
                    pair_pen = ((1.6 if self.shared_key(m, r) else 0) + (0.6 if (m['src'] != '-' and m['src'] == r['src']) else 0)
                                + self.var_pen(r['id'], env, 'rau') + (1.5 if env['lastRau'] == r['id'] else 0))
                for t in A['tb']:
                    k1 = self.dish_n(t)['k']
                    s = clamp(r025((env['kT'] - base['k']) / k1), 0.5, 2)
                    n = add_n(base, self.dish_n(t), s)
                    cost = cm[m['id']]['cost'] + cr[r['id']]['cost'] + ct[t['id']]['cost'] * s
                    if minmode:
                        sc = -cost - 0.01 * abs(n['k'] - env['kT'])
                    else:
                        sc = (-self.cost_pen(cost, env['target'], env['mode']) - self.nut_pen(n, env) - m_pen - pair_pen
                              - self.var_pen(t['id'], env, 'tb')
                              + 0.9 * self.like_of(ctx, m['id']) + 0.5 * self.like_of(ctx, r['id']) + 0.4 * self.like_of(ctx, t['id'])
                              + 1.0 * cm[m['id']]['fb'] + 0.6 * cr[r['id']]['fb'] + 0.3 * ct[t['id']]['fb']
                              + self.starch_pref(t, goal, env) + rng() * 0.45)
                    if best is None or sc > best['sc']:
                        best = {'sc': sc, 'm': m, 'r': r, 't': t, 's': s}
        return {'items': [{'d': best['t']['id'], 's': best['s'], 'role': 'tb'},
                          {'d': best['m']['id'], 's': 1, 'role': 'man'},
                          {'d': best['r']['id'], 's': 1, 'role': 'rau'}]}

    def pick_single(self, ctx, env, grp):
        A = ctx.F['allowed'][grp]
        P = ctx.input['people']
        unit = ctx.pr.unit
        if not A:
            return None
        best = None
        rng = env['rng']
        for d in A:
            s = self.single_scale(grp, d, env['kT'])
            n = scale_n(self.dish_n(d), s)
            cost = self.cost_of(d, s, P, env['stock'], unit)[0] / P
            if env['mode'] == 'min':
                sc = -cost
            else:
                sc = (-self.cost_pen(cost, env['target'], env['mode']) - self.nut_pen(n, env) * (0.6 if grp == 'nhe' else 1)
                      - self.var_pen(d['id'], env, grp) + 0.9 * self.like_of(ctx, d['id']) + self.fridge_bonus(d, env, ctx) + rng() * 0.6)
            if best is None or sc > best['sc']:
                best = {'sc': sc, 'd': d, 's': s}
        return {'items': [{'d': best['d']['id'], 's': best['s'], 'role': grp}]}

    # ----------------------------------------------------------------- bước 4: lập thực đơn
    def plan(self, ctx, mode, seed):
        inp, T = ctx.input, ctx.T
        P = inp['people']
        rng = mulberry32(seed * 7919 + 13)
        stock = dict(ctx.stock)
        seq = []
        for d in range(int(inp['days'])):
            for s in ctx.order:
                seq.append({'d': d, 's': s, 'w': ctx.shares[s]})
        rem_w = acc(x['w'] for x in seq)
        spent = 0
        static_per = inp['budget'] / rem_w / P
        used = {}
        days = [{'i': i, 'meals': []} for i in range(int(inp['days']))]
        last_src = last_rau = last_tb = None
        for idx, sl in enumerate(seq):
            # ngân sách bữa này: theo tỉ lệ cố định, chỉ siết lại khi các bữa trước đã chi vượt
            dynamic = max(0, inp['budget'] - spent) * sl['w'] / rem_w / P
            target = min(static_per * sl['w'] * 1.1, dynamic)
            rem_w -= sl['w']
            env = {'target': target, 'kT': T['kcal'] * sl['w'], 'pT': T['p'] * sl['w'], 'fT': T['f'] * sl['w'], 'fbT': T['fib'] * sl['w'],
                   'stock': stock, 'used': used, 'idx': idx, 'mode': mode, 'rng': rng,
                   'lastSrc': last_src, 'lastRau': last_rau, 'lastTb': last_tb, 'day': sl['d']}
            meal = self.pick_single(ctx, env, sl['s']) if sl['s'] in ('sang', 'nhe') else self.pick_combo(ctx, env)
            if not meal:
                continue
            for it in meal['items']:
                cost, _free = self.commit(self.cat.dish[it['d']], it['s'], P, stock, ctx.pr.unit)
                spent += cost
                used.setdefault(it['d'], []).append({'day': sl['d'], 'idx': idx})
            if sl['s'] in ('trua', 'toi'):
                last_src = self.cat.dish[meal['items'][1]['d']]['src']
                last_rau = meal['items'][2]['d']
                last_tb = meal['items'][0]['d']
            meal['slot'] = sl['s']
            days[sl['d']]['meals'].append(meal)
        return {'days': days, 'mode': mode, 'seed': seed}

    # ----------------------------------------------------------------- đổi món / tự chọn món
    def swap(self, ctx, plan_obj, di, mi, ii):
        meal = plan_obj['days'][di]['meals'][mi]
        it = meal['items'][ii]
        grp = it['role']
        P, unit = ctx.input['people'], ctx.pr.unit
        if not it.get('tried'):
            it['tried'] = [it['d']]
        day_ids = {x['d'] for m in plan_obj['days'][di]['meals'] for x in m['items']}
        near = set()
        for j in (di - 1, di + 1):
            if 0 <= j < len(plan_obj['days']):
                for m in plan_obj['days'][j]['meals']:
                    for x in m['items']:
                        near.add(x['d'])
        share = ctx.shares[meal['slot']]
        kT = ctx.T['kcal'] * share
        env = {'kT': kT, 'pT': ctx.T['p'] * share, 'fT': ctx.T['f'] * share, 'fbT': ctx.T['fib'] * share}
        cands = [d for d in ctx.F['allowed'][grp] if d['id'] not in it['tried']]
        if not cands:
            it['tried'] = [it['d']]
            cands = [d for d in ctx.F['allowed'][grp] if d['id'] != it['d']]
        if not cands:
            return False
        others = [x for j, x in enumerate(meal['items']) if j != ii]
        scored = []
        for d in cands:
            n = scale_n(self.dish_n(d), self.single_scale(grp, d, kT))
            for o in others:
                if o['role'] != 'tb':
                    n = add_n(n, self.dish_n(self.cat.dish[o['d']]), o['s'])
            cost = self.cost_of(d, 1, P, ctx.stock, unit)[0] / P
            sc = -cost / 6000 - (0.6 if grp == 'nhe' else 1) * self.nut_pen(n, env) + 0.9 * self.like_of(ctx, d['id'])
            if d['id'] in day_ids and not (grp == 'tb' and d['id'] == 'com_trang'):
                sc -= 3
            if d['id'] in near and grp != 'tb':
                sc -= 1
            scored.append({'d': d, 'sc': sc})
        scored.sort(key=lambda x: -x['sc'])
        pick = scored[0]['d']
        it['tried'].append(pick['id'])
        self.apply_dish(meal, it, pick, kT)
        return True

    def apply_dish(self, meal, it, d, kT):
        it['d'] = d['id']
        it['s'] = self.single_scale(it['role'], d, kT)
        # cân lại lượng tinh bột để giữ năng lượng bữa ăn
        tb = next((x for x in meal['items'] if x['role'] == 'tb'), None)
        if tb:
            k = 0
            for x in meal['items']:
                if x['role'] != 'tb':
                    k += self.dish_n(self.cat.dish[x['d']])['k'] * x['s']
            tb['s'] = clamp(r025((kT - k) / self.dish_n(self.cat.dish[tb['d']])['k']), 0.5, 2)

    def set_dish(self, ctx, plan_obj, di, mi, ii, dish_id):
        """Người dùng tự chọn một món cụ thể, chỉ trong danh sách món đã qua bộ lọc an toàn."""
        meal = plan_obj['days'][di]['meals'][mi]
        it = meal['items'][ii]
        d = self.cat.dish.get(dish_id)
        if not d or not any(x['id'] == dish_id for x in ctx.F['allowed'][it['role']]):
            return False
        self.apply_dish(meal, it, d, ctx.T['kcal'] * ctx.shares[meal['slot']])
        return True

    # ----------------------------------------------------------------- đánh giá thực đơn
    def evaluate(self, ctx, plan_obj):
        P, unit = ctx.input['people'], ctx.pr.unit
        stock = dict(ctx.stock)
        need = {}
        consumption = free = 0
        days = []
        for di, day in enumerate(plan_obj['days']):
            dc, dn = 0, dict(ZERO)
            meals = []
            for m in day['meals']:
                mc, mn = 0, dict(ZERO)
                items = []
                for it in m['items']:
                    d = self.cat.dish[it['d']]
                    cost, fr = self.commit(d, it['s'], P, stock, unit)
                    for id, q in d['items']:
                        need[id] = need.get(id, 0) + q * it['s'] * P
                    n = scale_n(self.dish_n(d), it['s'])
                    mc += cost
                    mn = add_n(mn, n)
                    free += fr
                    row = dict(it)
                    row.update({'cost': cost, 'free': fr, 'n': n})
                    items.append(row)
                dc += mc
                dn = add_n(dn, mn)
                meals.append({'slot': m['slot'], 'items': items, 'cost': mc, 'n': mn})
            consumption += dc
            days.append({'i': di, 'date': ctx.start + timedelta(days=di), 'meals': meals, 'cost': dc, 'n': dn})
        shop = []
        purchase = 0
        by_cat = {}
        for id in need:
            ing = self.cat.ing[id]
            have = min(ctx.stock.get(id, 0), need[id])
            to_buy = max(0, need[id] - ctx.stock.get(id, 0))
            buy = math.ceil(to_buy / ing['step'] - 1e-9) * ing['step'] if to_buy > 1e-6 else 0
            price = unit(id)
            cost = buy * price
            purchase += cost
            by_cat[ing['cat']] = by_cat.get(ing['cat'], 0) + cost
            shop.append({'id': id, 'need': need[id], 'have': have, 'toBuy': to_buy, 'buy': buy, 'cost': cost, 'unit': price,
                         'leftover': buy - to_buy, 'cat': ing['cat']})
        order = self.cat.cats
        shop.sort(key=lambda s: (order.index(s['cat']), -s['cost']))
        n_days = len(days) or 1
        total_n = dict(ZERO)
        for d in days:
            total_n = add_n(total_n, d['n'])
        nut_avg = scale_n(total_n, 1 / n_days)
        distinct = len({x['d'] for d in days for m in d['meals'] for x in m['items']})
        from_fridge = [s for s in shop if s['have'] > 0]
        leftover_value = 0
        for s in shop:
            leftover_value += s['leftover'] * s['unit']
        return {'days': days, 'shop': shop, 'byCat': by_cat, 'nutAvg': nut_avg, 'distinct': distinct, 'fromFridge': from_fridge,
                'totals': {'consumption': consumption, 'free': free, 'purchase': purchase, 'rounding': purchase - consumption,
                           'leftoverValue': leftover_value}}

    # ----------------------------------------------------------------- toàn bộ quy trình
    def run(self, inp, fridge, seed, today, saved=None):
        """Chạy cả quy trình. `saved` là thực đơn đã lưu (có thể đã đổi món): dùng lại nó thay vì lập mới,
        các số liệu còn lại (ngân sách tối thiểu, bộ lọc...) vẫn tính lại để báo cáo đầy đủ."""
        ctx = self.build_ctx(inp, fridge, today)
        P, n_days, meals = inp['people'], int(inp['days']), int(inp['meals'])
        portions = n_days * meals * P
        snack_portions = n_days * P if inp.get('snack') else 0
        blocked = eligibility(inp)
        if blocked:
            return {'blocked': blocked, 'ctx': ctx, 'input': inp, 'T': ctx.T, 'portions': portions, 'snackPortions': snack_portions,
                    'feasible': False, 'missing': [], 'seed': seed}
        ing = self.cat.ing
        # bước 1
        fridge_items = [id for id in ctx.stock if ctx.stock[id] > 0]
        fridge_value = 0
        for id in fridge_items:
            fridge_value += ctx.stock[id] * ctx.pr.unit(id)
        urgent_items = [id for id in fridge_items if ctx.urgent[id] <= 2 and ing[id]['cat'] != 'giavi']
        # bước 2
        F = ctx.F
        allowed_count = acc(len(v) for v in F['allowed'].values())
        hidden_hits = len([r for r in F['removed'] if any(x['type'] == 'al' and x['hidden'] for x in r['reasons'])])
        # bước 3: chi phí tối thiểu = thực đơn rẻ nhất đạt điều kiện (đã trừ đồ có sẵn)
        need = []
        for s in ctx.order:
            for g in (['tb', 'man', 'rau'] if s in ('trua', 'toi') else [s]):
                if g not in need:
                    need.append(g)
        # không đủ món an toàn: nhóm cần dùng không còn món nào, hoặc chỉ còn 1 món mặn cho thực đơn nhiều ngày
        min_of = lambda g: 2 if (g == 'man' and n_days >= 2) else 1   # noqa: E731
        missing = [g for g in need if len(F['allowed'][g]) < min_of(g)]
        min_total, min_eval, min_plan = math.inf, None, None
        if not missing:
            min_plan = self.plan(ctx, 'min', 1)
            min_eval = self.evaluate(ctx, min_plan)
            min_total = min_eval['totals']['consumption']
        tol = float(inp.get('tolerance') or 0)
        feasible = (not missing) and inp['budget'] + tol >= min_total
        tight = feasible and inp['budget'] < min_total
        # bước 4
        plan_obj = ev = None
        retried = fallback_min = False
        if feasible and saved is not None:
            plan_obj = saved
            ev = self.evaluate(ctx, plan_obj)
            retried, fallback_min = bool(saved.get('retried')), bool(saved.get('fallback_min'))
        elif feasible:
            plan_obj = self.plan(ctx, 'normal', seed)
            ev = self.evaluate(ctx, plan_obj)
            if ev['totals']['purchase'] > inp['budget']:
                p2 = self.plan(ctx, 'tight', seed)
                e2 = self.evaluate(ctx, p2)
                retried = True
                if e2['totals']['purchase'] < ev['totals']['purchase']:
                    plan_obj, ev = p2, e2
            # vẫn vượt: dùng thực đơn rẻ nhất nếu nó vừa ngân sách (chấp nhận lặp món)
            if ev['totals']['purchase'] > inp['budget'] and min_eval['totals']['purchase'] <= inp['budget']:
                plan_obj, ev, fallback_min = min_plan, min_eval, True
            # ghi cờ vào thực đơn để lưu và dựng lại báo cáo y hệt về sau
            plan_obj = dict(plan_obj)
            plan_obj['retried'], plan_obj['fallback_min'] = retried, fallback_min
        # kinh phí tối thiểu thực tế = tiền đi chợ của thực đơn rẻ nhất (đã làm tròn theo đơn vị bán)
        min_cash = min_eval['totals']['purchase'] if min_eval else math.inf
        return {'ctx': ctx, 'input': inp, 'T': ctx.T, 'portions': portions, 'snackPortions': snack_portions,
                'fridgeItems': fridge_items, 'fridgeValue': fridge_value, 'urgentItems': urgent_items,
                'allowedCount': allowed_count, 'hiddenHits': hidden_hits, 'missing': missing, 'minTotal': min_total,
                'minCash': min_cash, 'minEval': min_eval, 'feasible': feasible, 'tight': tight, 'tol': tol,
                'planObj': plan_obj, 'ev': ev, 'retried': retried, 'fallbackMin': fallback_min, 'seed': seed}

    def reevaluate(self, report):
        report['ev'] = self.evaluate(report['ctx'], report['planObj'])
        return report
