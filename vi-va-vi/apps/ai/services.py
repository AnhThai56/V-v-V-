"""Các tính năng AI. Nguyên tắc: AI chỉ TÌM và ĐỌC; mọi con số dinh dưỡng, dị ứng, ngân sách do engine tính.

Mỗi kết quả lấy từ web phải qua kiểm tra trước khi được dùng:
  - giá: con số phải xuất hiện trong trang đã đọc, nằm trong khoảng hợp lý so với giá tham chiếu, và đổi đúng đơn vị
  - công thức: nguyên liệu phải khớp danh mục (không khớp thì không nhận), món vào trạng thái "chờ duyệt" cho tới khi người có quyền duyệt
  - câu trả lời trợ lý: chỉ trích các đường dẫn đã thật sự đọc; hỏi về sức khỏe thì từ chối và chuyển bác sĩ
"""
import json
import math
import re
import threading
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse
from datetime import date, timedelta

from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import timezone

from apps.accounts import usage
from apps.catalog.catalog import get_catalog
from apps.catalog.models import Dish, DishItem, Ingredient, PriceQuote, PriceSettings, Supplier
from apps.pantry.parser import Parser, strip
from apps.planner.engine import hash01
from apps.web import fmt

from . import provider, safety
from .models import AIJob, ChatTurn, Citation, MissingIngredient, UserSource

PRICE_MIN_RATIO, PRICE_MAX_RATIO = 0.35, 3.0


# --------------------------------------------------------------------------- việc nền
STALE_JOB_MINUTES = 20


def fail_stale_jobs(minutes=STALE_JOB_MINUTES):
    """Việc nền chạy trong luồng của tiến trình web; máy chủ khởi động lại giữa chừng thì việc đó mất mà dòng ghi vẫn ghi "đang chạy".
    Việc đang chờ hoặc đang chạy quá `minutes` phút được đánh dấu lỗi để giao diện không quay mãi."""
    cutoff = timezone.now() - timedelta(minutes=minutes)
    return AIJob.objects.filter(status__in=('queued', 'running'), created_at__lt=cutoff).update(
        status='error', error='Bị gián đoạn (máy chủ khởi động lại hoặc quá thời gian), hãy chạy lại.', finished_at=timezone.now())


def start_job(user, kind, params, fn, sync=False):
    """Tạo AIJob rồi chạy `fn(job)` ở luồng nền (hoặc ngay lập tức khi AI_SYNC_JOBS bật, dùng cho test)."""
    fail_stale_jobs()
    job = AIJob.objects.create(user=user, kind=kind, params=params, mode='live' if provider.is_live() else 'mock', status='queued')
    sync_mode = sync or settings.AI_SYNC_JOBS

    def work():
        close_old_connections()
        j = AIJob.objects.get(pk=job.pk)
        j.status = 'running'
        j.save(update_fields=['status'])
        try:
            res, prov = fn(j)
            j.result = res
            j.status = 'done'
            mode = j.params.get('apply_mode')
            if j.kind == 'price_refresh' and mode in ('auto', 'review'):
                made, direct = apply_price_job(j, j.user, get_catalog(), force=(mode == 'auto'))
                j.params = {**j.params, 'applied': True, 'applied_direct': direct, 'applied_count': made}
            j.search_calls, j.fetch_calls = prov.usage.search_calls, prov.usage.fetch_calls
            j.tokens_in, j.tokens_out = prov.usage.tokens_in, prov.usage.tokens_out
            j.cost, j.engines = prov.usage.cost(), prov.usage.engines_label()
        except provider.AIError as e:
            j.status, j.error = 'error', str(e)[:400]
        except Exception as e:      # không để luồng nền chết im lặng
            j.status, j.error = 'error', f'Lỗi không mong đợi: {type(e).__name__}'
        j.finished_at = timezone.now()
        j.save()
        if not sync_mode:
            connection.close()

    if sync_mode:
        work()
        job.refresh_from_db()
    else:
        threading.Thread(target=work, daemon=True).start()
    return job


def user_domains(user, kind):
    return [s.domain for s in UserSource.objects.filter(user=user, kind=kind, active=True)]


def clean_domain(raw):
    raw = (raw or '').strip().lower()
    raw = re.sub(r'^https?://', '', raw).split('/')[0].removeprefix('www.')
    return raw if re.fullmatch(r'[a-z0-9][a-z0-9.-]*\.[a-z]{2,}', raw) else ''


# --------------------------------------------------------------------------- 1. Cập nhật giá từ web
UNIT_BASE = {'kg': 1000, 'ký': 1000, 'ky': 1000, 'g': 1, 'gam': 1, 'gram': 1, 'lạng': 100, 'lít': 1000, 'lit': 1000, 'l': 1000, 'ml': 1}
COUNT_UNITS = {'cái': 1, 'quả': 1, 'trái': 1, 'ổ': 1, 'hộp': 1, 'miếng': 1, 'chai': 1, 'gói': 1, 'chục': 10, 'vỉ': 10, 'khay': 1}
PRICE_SYSTEM = ('Bạn đọc nội dung MỘT trang web và trích giá bán của sản phẩm cần tìm. Chỉ dùng văn bản được cung cấp, không suy đoán. '
                'Trả về json đúng dạng: {"found": true, "page_type": "product", "same_product": true, "product": "Thịt ba rọi heo", '
                '"price_vnd": 145000, "per_quantity": 1, "per_unit": "kg", "price_text": "145.000đ/kg", "as_of": null}. '
                'Quy tắc: page_type là "product" nếu trang bán một sản phẩm, "listing" nếu trang liệt kê nhiều sản phẩm (khi đó chỉ lấy giá của sản phẩm '
                'khớp nhất với sản phẩm cần tìm và ghi tên sản phẩm đó ở product), "article" nếu là bài viết, tin tức hoặc công thức nấu ăn; '
                'same_product=false nếu sản phẩm chính của trang khác loại với sản phẩm cần tìm (ví dụ cần thịt heo mà trang bán thịt bò); '
                'chỉ lấy giá của sản phẩm chính của trang, không lấy giá sản phẩm gợi ý hay sản phẩm liên quan; '
                'price_vnd là số tiền VND cho per_quantity per_unit (per_unit là một trong kg, g, lít, ml, cái, quả, ổ, hộp, miếng, chai, gói); '
                'price_text chép nguyên chuỗi giá như trên trang; as_of là ngày áp dụng giá dạng YYYY-MM-DD nếu trang ghi rõ, không thì null. '
                'Nếu không thấy giá của đúng sản phẩm thì trả về {"found": false}.')

# Đường dẫn của bài viết, tin tức, công thức: không phải trang bán hàng nên không dùng để lấy giá
ARTICLE_PATHS = ('/search', '/tim-kiem', '/kinh-nghiem', '/tin-tuc', '/bai-viet', '/blog', '/cong-thuc', '/mon-ngon', '/khuyen-mai', '/news', '/tuyen-dung',
                 '/tag/', '/tags/', '/chuyen-muc', '/danh-muc-bai-viet')
STALE_PRICE_DAYS = 45


def price_per_pack(ing, price_vnd, per_qty, per_unit):
    """Đổi giá trên trang về VND cho `pricePer` đơn vị gốc của nguyên liệu. Trả None nếu không đổi được."""
    u = (per_unit or '').strip().lower()
    try:
        price, q = float(price_vnd), float(per_qty or 1)
    except (TypeError, ValueError):
        return None
    if price <= 0 or q <= 0:
        return None
    base = ing['u']
    if u in UNIT_BASE:
        grams = UNIT_BASE[u] * q
        if base in ('g', 'ml'):
            unit_price = price / grams
        else:                                      # giá theo kg nhưng đơn vị gốc là cái/quả: nhân khối lượng 1 cái
            unit_price = price / grams * ing['grams']
    elif u in COUNT_UNITS and base not in ('g', 'ml'):
        unit_price = price / (q * COUNT_UNITS[u])
    else:
        return None
    return unit_price * ing['pricePer']


def price_in_text(price, text):
    t = re.sub(r'(?<=\d)[.,\s](?=\d{3}(?!\d))', '', text or '')
    return str(int(round(float(price)))) in t


PRICE_HINT = re.compile(r'(?<!\d)\d{1,3}(?:[.,]\d{3})+(?!\d)|(?<!\d)\d+\s*(?:đồng|đ|₫|vnđ|vnd)(?!\w)', re.I)
MAX_READ_PAGES = 3      # số trang đọc được (có nội dung) cho mỗi mục
MAX_TRIES = 8           # số đường dẫn thử tối đa cho mỗi mục, kể cả trang không đọc được


def has_price_text(text):
    """Nội dung có chỗ nào trông như giá (123.000 hoặc 15000đ) không; không có thì khỏi nhờ mô hình đọc."""
    return bool(PRICE_HINT.search(text or ''))


def parent_listing(url):
    """Trang danh mục cấp 1 của một trang sản phẩm (…/thit-heo/suon-non → …/thit-heo). Nhiều trang sản phẩm tải giá bằng JavaScript
    nên công cụ đọc trang không thấy giá, trong khi trang danh mục đã có sẵn giá nhiều sản phẩm."""
    u = urlparse(url)
    segs = [s for s in (u.path or '').split('/') if s]
    return f'{u.scheme}://{u.netloc}/{segs[0]}' if len(segs) >= 2 else ''


def is_article_url(url):
    u = urlparse(url)
    path = (u.path or '').lower().rstrip('/')
    q = (u.query or '').lower()
    return any(x in path + '/' for x in ARTICLE_PATHS) or path.endswith('/tag') or 'query=' in q or 'router=' in q


def rank_hits(ing_name, hits):
    """Bỏ trang bài viết; xếp trang có đường dẫn/tiêu đề khớp nhiều từ của tên nguyên liệu lên trước (giữ thứ tự xếp hạng của công cụ khi bằng điểm)."""
    toks = {t for t in re.split(r'[^a-z0-9]+', strip(ing_name.lower())) if len(t) >= 2}

    def score(h):
        hay = set(re.split(r'[^a-z0-9]+', strip((urlparse(h.url).path + ' ' + h.title).lower())))
        return len(toks & hay)

    keep = [h for h in hits if not is_article_url(h.url)]
    return [h for _i, h in sorted(enumerate(keep), key=lambda ih: (-score(ih[1]), ih[0]))]


def parse_as_of(v, today):
    """Ngày áp dụng giá do mô hình đọc từ trang; không hợp lệ hoặc ở tương lai thì bỏ."""
    try:
        d = date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None
    return d if d <= today else None


def price_targets(cat, p):
    """Các mục cần tìm giá: (nguyên liệu, mã nhà bán hoặc '', nhãn, tên miền). `pairs` là danh sách (mã nguyên liệu, mã nhà bán)."""
    if p.get('pairs'):
        return [(cat.ing[c], sid, cat.sup[sid]['name'], cat.sup[sid]['site']) for c, sid in p['pairs']
                if c in cat.ing and sid in cat.sup and cat.sup[sid]['site']]
    ings = [cat.ing[c] for c in p.get('ingredients', []) if c in cat.ing][:10]
    sups = [cat.sup[s] for s in p.get('suppliers', []) if s in cat.sup and cat.sup[s]['site']]
    out = []
    for i in ings:
        out += [(i, s['id'], s['name'], s['site']) for s in sups]
        out += [(i, '', d, d) for d in p.get('domains', [])]
    return out


def run_price_refresh(job, cat):
    ps = PriceSettings.get()
    prov = provider.get_provider()
    p = job.params
    targets = price_targets(cat, p)
    result = {'mode': 'live' if prov.live else 'mock', 'quotes': [], 'errors': [], 'total': len(targets)}
    today = date.today().isoformat()
    if not prov.live:
        for ing, sid, label, domain in targets:
            old = ing['prices'].get(sid) if sid else None
            if old is None:
                continue
            price = round(old * (1 + (hash01(ing['id'] + sid + 'ai') - 0.5) * 0.08) / 100) * 100
            result['quotes'].append({'ing': ing['id'], 'name': ing['name'], 'sid': sid, 'supplier': label, 'price': price, 'old': old,
                                     'url': f'https://{domain}', 'title': 'Dữ liệu mẫu (chưa có khóa AI)', 'status': 'ok', 'note': 'Mô phỏng', 'mock': True, 'on': today})
        return result, prov
    budget_calls = int(p.get('budget_calls') or 24)
    for n, (ing, sid, label, domain) in enumerate(targets):
        if prov.usage.search_calls + prov.usage.fetch_calls >= budget_calls:
            result['errors'].append(f'Đã đạt giới hạn {budget_calls} lần gọi trong một lượt, còn {len(targets) - n} mục chưa tìm.')
            break
        job.params = {**job.params, 'progress': [n, len(targets)]}
        job.save(update_fields=['params'])
        try:
            found = [h for h in prov.search(f'{ing["name"]} giá', limit=6, ori_question=f'Giá {ing["name"]} bao nhiêu', domains=[domain])
                     if provider.domain_ok(h.url, [domain])]
            if not found:
                result['errors'].append(f'{ing["name"]} · {label}: không tìm thấy trang trên {domain}.')
                continue
            hits = rank_hits(ing['name'], found)
            if not hits:
                result['errors'].append(f'{ing["name"]} · {label}: {domain} chỉ có bài viết, chưa thấy trang sản phẩm (nhập giá tay hoặc đổi công cụ tìm).')
                continue
            quote, whys = None, []
            cands = list(hits[:6])                   # trang khớp tên nhất trước; cuối cùng thêm trang danh mục của trang đầu tiên làm phương án cuối
            for h in hits[:2]:
                par = parent_listing(h.url)
                if par and par not in {c.url for c in cands} and not is_article_url(par):
                    cands.append(provider.Page(url=par, engine=h.engine))
                    break
            read = tries = 0
            for h in cands:
                if read >= MAX_READ_PAGES or tries >= MAX_TRIES or prov.usage.search_calls + prov.usage.fetch_calls >= budget_calls:
                    break
                tries += 1
                try:
                    page = prov.fetch(h.url, min_chars=500)       # quá ngắn thì thử công cụ đọc trang còn lại
                except provider.PageError as e:
                    whys.append(str(e))                           # trang không đọc được không tính vào số trang đã đọc
                    continue
                read += 1

                def ask(pg):
                    return prov.chat_json([{'role': 'system', 'content': PRICE_SYSTEM},
                                           {'role': 'user', 'content': f'Sản phẩm cần tìm: {ing["name"]}\nTrang: {pg.url}\nNội dung:\n{pg.text}'}], max_tokens=300)

                data = ask(page) if has_price_text(page.text) else {}
                if not data.get('found'):
                    alt = _other_reader(prov, h.url, page)           # công cụ đọc trang kia có thể lấy được khối giá mà công cụ này bỏ sót
                    alt_data = ask(alt) if alt is not None and has_price_text(alt.text) else {}
                    if alt_data.get('found'):
                        page, data = alt, alt_data
                        prov.learn(h.url, alt.engine)
                if not data.get('found'):
                    whys.append('trang không có giá rõ ràng' if has_price_text(page.text) else 'trang không hiển thị giá (giá thường tải bằng JavaScript hoặc theo cửa hàng)')
                    continue
                page_type = str(data.get('page_type') or '').lower()
                if page_type == 'article' or data.get('is_product_page') is False:
                    whys.append('trang không phải trang sản phẩm')
                    continue
                if data.get('same_product') is False:
                    whys.append('sản phẩm trên trang khác loại với nguyên liệu cần tìm')
                    continue
                conv = price_per_pack(ing, data.get('price_vnd'), data.get('per_quantity'), data.get('per_unit'))
                if conv is None or not price_in_text(data.get('price_vnd'), page.text):
                    whys.append('giá không khớp nội dung trang, bỏ qua')
                    continue
                ratio = conv / ing['base']
                as_of = parse_as_of(data.get('as_of'), date.today())
                old_price = as_of is not None and (date.today() - as_of).days > STALE_PRICE_DAYS
                notes = []
                if not ps.min_ratio <= ratio <= ps.max_ratio:
                    notes.append(f'Lệch {ratio:.1f} lần so với giá tham chiếu')
                if old_price:
                    notes.append(f'Trang ghi giá ngày {as_of.strftime("%d/%m/%Y")}')
                if page_type == 'listing':
                    notes.append('Lấy từ trang danh sách nhiều sản phẩm')
                quote = {'ing': ing['id'], 'name': ing['name'], 'sid': sid, 'supplier': label, 'price': round(conv), 'old': ing['prices'].get(sid) if sid else None,
                         'url': page.url, 'title': page.title or h.title, 'status': 'review' if notes else 'ok',
                         'via': h.engine if h.engine == page.engine else f'{h.engine}→{page.engine}',
                         'note': ('; '.join(notes) + ', cần xác nhận') if notes else '', 'mock': False,
                         'on': (as_of or date.today()).isoformat()}
                break
            if quote:
                result['quotes'].append(quote)
            else:
                result['errors'].append(f'{ing["name"]} · {label}: ' + ('; '.join(w.rstrip('.') for w in dict.fromkeys(whys)) or 'trang không có giá rõ ràng') + '.')
        except provider.FatalAIError as e:
            result['errors'].append(f'{ing["name"]} · {label}: {e}')
            break                                    # sai khóa hoặc hết số dư: dừng cả lượt
        except provider.AIError as e:
            result['errors'].append(f'{ing["name"]} · {label}: {e}')
    return result, prov


def _on(q):
    try:
        return date.fromisoformat(str(q.get('on'))[:10])
    except ValueError:
        return date.today()


def apply_price_job(job, user, cat, force=None):
    """Ghi các báo giá của một lượt chạy vào bảng giá. Chỉ nhân viên hoặc chế độ demo mới áp dụng thẳng; còn lại chờ duyệt."""
    direct = force if force is not None else (user.is_staff or settings.DEMO_MODE)
    made = 0
    for q in job.result.get('quotes', []):
        if not q.get('sid'):
            continue                                  # nguồn riêng của người dùng chưa gắn nhà bán: chỉ để xem
        ing = Ingredient.objects.filter(code=q['ing']).first()
        sup = Supplier.objects.filter(code=q['sid']).first()
        if not ing or not sup:
            continue
        status = 'ok' if (direct and q['status'] == 'ok') else 'review'
        PriceQuote.objects.create(
            ingredient=ing, supplier=sup, price=q['price'], observed_on=_on(q), kind='seed' if q.get('mock') else 'ai', status=status,
            source_url=q['url'][:500], source_title=(q.get('title') or '')[:200],
            note=(q.get('note') or ('Mô phỏng AI (không có khóa)' if q.get('mock') else ''))[:300])
        made += 1
    for q in job.result.get('quotes', []):
        Citation.objects.get_or_create(job=job, url=q['url'][:500], defaults={'title': (q.get('title') or '')[:200]})
    return made, direct


# --------------------------------------------------------------------------- 1b. So sánh sản phẩm ở nhiều nơi bán, chọn rẻ nhất
# AI tìm và đọc các sản phẩm liên quan ở từng nơi bán, rồi lọc bỏ sản phẩm không đúng loại hàng. Việc đổi về đơn giá, tính tiền theo gói thực mua,
# kiểm tra số có trong trang và chọn rẻ nhất do code làm: mô hình không được tự quyết con số hay thứ hạng.
COMPARE_LIMITS = {'free': (5, 2), 'premium': (10, 4)}     # (số nguyên liệu, số nơi bán) tối đa mỗi lượt theo gói
COMPARE_PAGES = 3                                          # số trang đọc được cho mỗi nguyên liệu ở mỗi nơi bán
COMPARE_WORKERS = 6                                        # số luồng chạy song song (mỗi luồng lo một cặp nguyên liệu và nơi bán)
CALLS_PER_TASK = 7                                         # số lần gọi mạng (tìm, đọc trang, đọc lại) tối đa cho một cặp nguyên liệu và nơi bán
MAX_CALLS = 280                                            # trần cứng số lần gọi mạng của một lượt, để một lượt không tốn quá vài chục cent
PER_PROVIDER_ENOUGH = 4                                    # đủ số sản phẩm hợp lệ ở một nơi bán thì dừng đọc thêm trang
MAX_CANDIDATES = 12                                        # số sản phẩm tối đa đưa cho mô hình lọc ở mỗi nguyên liệu
SUSPECT_RATIO = 0.5                                        # đơn giá thấp hơn mức này x trung vị các sản phẩm còn lại thì nghi nhầm đơn vị
PACK_AMBIGUOUS = {'hộp', 'gói', 'chai', 'khay'}            # đơn vị chứa không nói rõ bên trong bao nhiêu: không dùng để đoán cỡ gói
COMPARE_SYSTEM = ('Bạn đọc nội dung MỘT trang web bán hàng và liệt kê các sản phẩm đang bán khớp với nguyên liệu cần tìm. Chỉ dùng văn bản được cung cấp, '
                  'không suy đoán. Trả về json đúng dạng: {"page_type": "product", "products": [{"name": "Thịt ba rọi heo CP khay 500g", "brand": "CP", '
                  '"price_vnd": 62500, "per_quantity": 500, "per_unit": "g", "fixed_pack": true, "price_text": "62.500đ"}]}. '
                  'Quy tắc: tối đa 6 sản phẩm; page_type là "product" nếu trang bán một sản phẩm (chỉ lấy sản phẩm chính, không lấy sản phẩm gợi ý), '
                  '"listing" nếu trang liệt kê nhiều sản phẩm (lấy các sản phẩm khớp, mỗi sản phẩm một dòng), "article" nếu là bài viết hay tin tức (products rỗng); '
                  'chỉ lấy sản phẩm cùng loại thực phẩm với nguyên liệu cần tìm, các quy cách, nhãn hiệu, khối lượng khác nhau của cùng loại đều lấy; '
                  'price_vnd là giá bán hiện tại (đã giảm nếu có) cho per_quantity per_unit (per_unit là một trong kg, g, lít, ml, cái, quả, ổ, hộp, miếng, chai, gói); '
                  'nếu tên hay mô tả sản phẩm ghi khối lượng hoặc dung tích (ví dụ 280g, 2L, khay 500g, hộp 10 quả) thì per_quantity và per_unit phải là đúng khối lượng, dung tích '
                  'hay số lượng đó, không dùng "gói" hay "hộp" làm đơn vị; '
                  'fixed_pack là true nếu sản phẩm chỉ bán nguyên gói, chai, khay, hộp, túi theo quy cách ghi sẵn (không mua lẻ được), false nếu bán theo cân hoặc '
                  'mua số lượng tùy ý (rau củ, thịt cân); '
                  'price_text chép nguyên chuỗi giá như trên trang. Không thấy sản phẩm khớp thì trả {"products": []}.')
JUDGE_SYSTEM = ('Bạn lọc danh sách sản phẩm đã đọc từ các cửa hàng để so giá một nguyên liệu nấu ăn. Giữ sản phẩm đúng loại thực phẩm tươi hoặc sơ chế cơ bản '
                'mà người nấu cần; loại sản phẩm khác loài hoặc khác phần (ví dụ bò thay vì heo), đã tẩm ướp hay chế biến sẵn, đóng hộp, đồ nguội, combo nhiều món, '
                'quà tặng, hàng cao cấp khác hẳn phân khúc, và sản phẩm có đơn giá thấp hay cao bất thường so với các sản phẩm còn lại (nghi nhầm đơn vị hay khối lượng). '
                'Bạn KHÔNG tính giá và KHÔNG chọn rẻ nhất, việc đó do chương trình làm. '
                'Trả về json đúng dạng: {"keep": [0, 2], "drop": [{"i": 1, "why": "đã tẩm ướp"}]}, i là số thứ tự trong danh sách đã cho.')


class CallBudget:
    """Số lần gọi mạng (tìm hoặc đọc trang) tối đa cho một lượt. Xin trước khi gọi nên chặn đúng giới hạn dù nhiều luồng cùng chạy."""

    def __init__(self, limit):
        self.limit, self.used, self._lock = int(limit), 0, threading.Lock()

    def take(self):
        with self._lock:
            if self.used >= self.limit:
                return False
            self.used += 1
            return True


def compare_providers(cat, sups, domains):
    """[(mã nhà bán hoặc '', nhãn, tên miền)]: nhà bán trong danh mục trước, nguồn riêng của người dùng sau."""
    out = [(s, cat.sup[s]['name'], cat.sup[s]['site']) for s in sups if s in cat.sup and cat.sup[s]['site']]
    out += [('', d, d) for d in domains if d and d not in {o[2] for o in out}]
    return out


def _pack_base(ing, per_qty, per_unit):
    """Một gói có bao nhiêu đơn vị gốc của nguyên liệu (g, ml hoặc cái). None nếu không biết chắc (đơn vị chứa mơ hồ như hộp, gói, chai)."""
    u = (per_unit or '').strip().lower()
    try:
        q = float(per_qty or 1)
    except (TypeError, ValueError):
        return None
    if q <= 0 or u in PACK_AMBIGUOUS:
        return None
    base = ing['u']
    if u in UNIT_BASE:
        amount = UNIT_BASE[u] * q
        if base in ('g', 'ml'):
            return amount
        return amount / ing['grams'] if ing.get('grams') else None
    if u in COUNT_UNITS and base not in ('g', 'ml'):
        return q * COUNT_UNITS[u]
    return None


def _spend(c, ing, buy):
    """Số tiền thực phải trả để có `buy` đơn vị gốc: bán nguyên gói thì phải mua trọn số gói, bán theo cân thì tính đúng lượng cần. Trả (tiền, số gói)."""
    if c.get('pack'):
        packs = max(1, math.ceil(buy / c['pack'] - 1e-9))
        return packs * c['pack_price'], packs
    return c['price'] * buy / ing['pricePer'], 0


def _page_products(prov, ing, page):
    """Các sản phẩm khớp trên một trang, đã đổi về VND cho `pricePer` đơn vị gốc. Số không có trong trang hoặc không đổi được đơn vị thì bỏ."""
    data = prov.chat_json([{'role': 'system', 'content': COMPARE_SYSTEM},
                           {'role': 'user', 'content': f'Nguyên liệu cần tìm: {ing["name"]}\nTrang: {page.url}\nNội dung:\n{page.text}'}], max_tokens=900)
    if not isinstance(data, dict) or str(data.get('page_type') or '').lower() == 'article':
        return []
    out = []
    for p in (data.get('products') or [])[:6]:
        if not isinstance(p, dict) or not str(p.get('name') or '').strip():
            continue
        conv = price_per_pack(ing, p.get('price_vnd'), p.get('per_quantity'), p.get('per_unit'))
        if conv is None or not price_in_text(p.get('price_vnd'), page.text):
            continue
        pack = _pack_base(ing, p.get('per_quantity'), p.get('per_unit')) if p.get('fixed_pack') is True else None
        out.append({'name': str(p['name']).strip()[:140], 'brand': str(p.get('brand') or '')[:40], 'price': round(conv),
                    'text': str(p.get('price_text') or '')[:40],
                    'pack': round(pack, 2) if pack else 0, 'pack_price': float(p['price_vnd']) if pack else 0,
                    'pack_text': f'{float(p.get("per_quantity") or 1):g} {str(p.get("per_unit") or "").strip()}' if pack else ''})
    return out


def _other_reader(prov, url, page, budget=None):
    """Bản của trang do công cụ đọc trang CÒN LẠI trả về (hoặc None). Mỗi công cụ bóc trang theo cách riêng: có trang công cụ này chỉ lấy được
    phần chân trang mà công cụ kia lấy đủ khối giá sản phẩm (đã gặp với Co.opmart: Tavily Extract không có giá, DeepSeek Fetch có).
    Công cụ kia đã báo lỗi 2 lần với tên miền này (Bách Hóa Xanh: DeepSeek Fetch luôn 404) thì khỏi thử nữa, đỡ tốn lượt gọi và thời gian."""
    if not page.engine or not hasattr(prov, 'learn'):
        return None
    fails = getattr(prov, 'alt_failed', None)
    key = (provider.host_of(url), page.engine)
    if fails is not None and fails.get(key, 0) >= 2:
        return None
    if budget is not None and not budget.take():
        return None
    try:
        alt = prov.fetch(url, min_chars=500, skip=(page.engine,))
    except provider.PageError:
        if fails is not None:
            fails[key] = fails.get(key, 0) + 1
        return None
    return alt if alt.text.strip() != page.text.strip() else None


def _provider_candidates(prov, ing, sid, label, domain, budget):
    """Tìm rồi đọc tối đa COMPARE_PAGES trang của một nơi bán; trả (danh sách sản phẩm, lý do nếu không có gì)."""
    if not budget.take():
        return [], 'đã hết giới hạn gọi trong một lượt'
    found = [h for h in prov.search(f'{ing["name"]} giá', limit=8, ori_question=f'Giá {ing["name"]} bao nhiêu', domains=[domain])
             if provider.domain_ok(h.url, [domain])]
    if not found:
        return [], f'không tìm thấy trang trên {domain}'
    hits = rank_hits(ing['name'], found)
    if not hits:
        return [], f'{domain} chỉ có bài viết, chưa thấy trang sản phẩm'
    urls = list(hits[:6])
    par = parent_listing(hits[0].url)
    if par and par not in {h.url for h in urls} and not is_article_url(par):
        urls.append(provider.Page(url=par, engine=hits[0].engine))      # trang danh mục: phương án cuối khi trang sản phẩm không có giá
    out, whys, read, tries = [], [], 0, 0
    for h in urls:
        if read >= COMPARE_PAGES or tries >= MAX_TRIES or len(out) >= PER_PROVIDER_ENOUGH:
            break
        if not budget.take():
            whys.append('đã hết giới hạn gọi trong một lượt')
            break
        tries += 1
        try:
            page = prov.fetch(h.url, min_chars=500)
        except provider.PageError as e:
            whys.append(str(e))
            continue
        read += 1
        prods = _page_products(prov, ing, page) if has_price_text(page.text) else []
        if not prods:
            alt = _other_reader(prov, h.url, page, budget)
            alt_prods = _page_products(prov, ing, alt) if alt is not None and has_price_text(alt.text) else []
            if alt_prods:
                prods, page = alt_prods, alt
                prov.learn(h.url, alt.engine)               # các trang sau của tên miền này thử công cụ đọc được trước
        if not prods and not has_price_text(page.text):
            whys.append('trang không hiển thị giá (giá thường tải bằng JavaScript hoặc theo cửa hàng)')
        for c in prods:
            out.append({**c, 'sid': sid, 'supplier': label, 'domain': domain, 'url': page.url, 'title': page.title or h.title,
                        'via': h.engine if h.engine == page.engine else f'{h.engine}→{page.engine}'})
    return out, '; '.join(w.rstrip('.') for w in dict.fromkeys(whys)) or 'không thấy sản phẩm khớp'


def _compare_item(prov, ing, buy, cands, ps):
    """Lọc rồi chọn rẻ nhất cho một nguyên liệu. Mô hình chỉ loại sản phẩm sai loại; giá, số gói phải mua và thứ hạng do code tính."""
    seen, uniq = set(), []
    for c in sorted(cands, key=lambda c: c['price']):
        key = (c['url'], c['name'].lower(), c['price'])
        if key not in seen:
            seen.add(key)
            uniq.append(dict(c))
    cands = uniq[:MAX_CANDIDATES]
    for c in cands:
        ratio = c['price'] / ing['base']
        pre = c.pop('pre_drop', '')                   # lý do loại có sẵn (chế độ mẫu mô phỏng bước AI lọc)
        c['kept'] = not pre and ps.min_ratio <= ratio <= ps.max_ratio
        c['why'] = pre or ('' if c['kept'] else f'giá lệch {ratio:.1f} lần so với giá tham chiếu')
        spend, packs = _spend(c, ing, buy)
        c['spend'], c['packs'] = round(spend), packs
        c['leftover'] = round(packs * c['pack'] - buy, 2) if packs else 0
    pool = [i for i, c in enumerate(cands) if c['kept']]
    judge = 'none' if not pool else 'single' if len(pool) == 1 else 'mock' if not prov.live else 'ai'
    if judge == 'ai':
        try:
            listing = [{'i': i, 'cửa hàng': cands[i]['supplier'], 'tên': cands[i]['name'], 'giá': cands[i]['text'] or f'{cands[i]["price"]}đ',
                        'quy cách': cands[i].get('pack_text') or '', 'đơn giá': f'{cands[i]["price"]}đ/{fmt.per_unit(ing)}'} for i in pool]
            data = prov.chat_json([{'role': 'system', 'content': JUDGE_SYSTEM},
                                   {'role': 'user', 'content': f'Nguyên liệu cần mua: {ing["name"]}\nDanh sách:\n' + json.dumps(listing, ensure_ascii=False)}], max_tokens=500)
            keep = {i for i in (data.get('keep') or []) if isinstance(i, int) and not isinstance(i, bool) and i in pool} if isinstance(data, dict) else set()
            why = {d['i']: str(d.get('why') or '')[:80] for d in (data.get('drop') or []) if isinstance(d, dict) and isinstance(d.get('i'), int)} if isinstance(data, dict) else {}
            if keep:
                for i in pool:
                    if i not in keep:
                        cands[i]['kept'], cands[i]['why'] = False, 'AI loại: ' + (why.get(i) or 'không đúng loại hàng cần mua')
            else:
                judge = 'fallback'                      # mô hình không giữ cái nào: giữ hết để không mất kết quả, đánh dấu cần xác nhận
        except provider.FatalAIError:
            raise
        except provider.AIError:
            judge = 'fallback'
    kept = [i for i, c in enumerate(cands) if c['kept']]
    if len(kept) >= 3:
        # Chốt chặn bằng code: giá thấp hẳn so với các sản phẩm còn lại thường là nhầm đơn vị (trang ghi giá cho một gói mà đề tên "kg"),
        # nên không được chọn làm "rẻ nhất". Vẫn hiện ra để người dùng tự kiểm tra trên trang.
        for i in kept:
            others = sorted(cands[j]['price'] for j in kept if j != i)
            mid = others[len(others) // 2] if len(others) % 2 else (others[len(others) // 2 - 1] + others[len(others) // 2]) / 2
            if cands[i]['price'] < SUSPECT_RATIO * mid:
                cands[i]['suspect'] = True
                cands[i]['why'] = f'giá thấp bất thường so với {len(others)} sản phẩm còn lại, nghi nhầm đơn vị, hãy kiểm tra trên trang'
    eligible = [i for i in kept if not cands[i].get('suspect')] or kept
    # Rẻ nhất = số tiền thật phải trả để đủ lượng cần (gồm làm tròn lên số gói), không chỉ đơn giá. Bằng nhau thì xét đơn giá rồi thứ tự cửa hàng.
    best = min(eligible, key=lambda i: (cands[i]['spend'], cands[i]['price'])) if eligible else None
    refs = [v for v in ing['prices'].values() if v]
    ref_unit = min(refs) if refs else ing['base']
    pick = cands[best] if best is not None else None
    if pick is not None and pick['leftover'] > 1e-6:
        pick['leftover_text'] = fmt.qty(ing, pick['leftover'])
    return {'ing': ing['id'], 'name': ing['name'], 'buy': buy, 'buy_text': fmt.qty(ing, buy), 'per': fmt.per_unit(ing), 'cands': cands, 'best': best,
            'pick': pick, 'judge': judge, 'ref_unit': ref_unit, 'est_cost': pick['spend'] if pick else 0,
            'ref_cost': round(ref_unit * buy / ing['pricePer']) if pick else 0}


def _finish_compare(result, items, cat, today, mock):
    """Gom tổng tiền, nhóm theo nơi mua và danh sách báo giá (rẻ nhất của từng nơi bán) để áp dụng vào bảng giá."""
    groups, quotes = {}, []
    for it in items:
        if it['best'] is None:
            continue
        b = it['cands'][it['best']]
        g = groups.setdefault(b['sid'] or b['domain'], {'label': b['supplier'], 'sid': b['sid'], 'items': [], 'subtotal': 0})
        g['items'].append(it['name'])
        g['subtotal'] += it['est_cost']
        by_sid = {}
        for c in it['cands']:
            if c['kept'] and not c.get('suspect') and c['sid'] and (c['sid'] not in by_sid or c['price'] < by_sid[c['sid']]['price']):
                by_sid[c['sid']] = c
        for sid, c in by_sid.items():
            n_kept = sum(1 for x in it['cands'] if x['kept'] and not x.get('suspect') and x['sid'] == sid)
            quotes.append({'ing': it['ing'], 'name': it['name'], 'sid': sid, 'supplier': c['supplier'], 'price': c['price'], 'old': cat.ing[it['ing']]['prices'].get(sid),
                           'url': c['url'], 'title': c['title'] or c['name'], 'status': 'review' if it['judge'] == 'fallback' else 'ok', 'via': c.get('via', ''),
                           'note': f'Rẻ nhất trong {n_kept} sản phẩm đã đọc: {c["name"]}' + ('; AI lọc không thành công, cần xác nhận' if it['judge'] == 'fallback' else ''),
                           'mock': mock, 'on': today})
    got = [it for it in items if it['best'] is not None]
    est, ref = sum(i['est_cost'] for i in got), sum(i['ref_cost'] for i in got)
    result['compare'].update({'items': items, 'est_total': est, 'ref_total': ref, 'saving': ref - est, 'saving_abs': abs(ref - est), 'found': len(got),
                              'groups': sorted(groups.values(), key=lambda g: -g['subtotal'])})
    result['quotes'] = quotes
    return result


def _mock_compare(result, items, provs, cat, today):
    """Chế độ mẫu (chưa có khóa AI): vài sản phẩm giả lập quanh giá trong bảng, ghi nhãn mẫu, không giả làm kết quả thật."""
    ps = PriceSettings.get()
    out = []
    for ing, buy in items:
        cands = []
        for sid, label, domain in provs:
            old = ing['prices'].get(sid) if sid else None
            if old is None:
                continue
            for suffix, mul in (('quy cách tiết kiệm', 0.93), ('khay 500g', 1.04), ('loại cao cấp', 1.32)):
                price = round(old * (mul + (hash01(ing['id'] + sid + suffix) - 0.5) * 0.06) / 100) * 100
                cands.append({'name': f'{ing["name"]} {suffix} (mẫu)', 'brand': '', 'price': price, 'text': f'{price:,}đ'.replace(',', '.'), 'sid': sid,
                              'supplier': label, 'domain': domain, 'url': f'https://{domain}', 'title': 'Dữ liệu mẫu (chưa có khóa AI)', 'via': 'mẫu',
                              'pre_drop': 'AI loại (mẫu): khác phân khúc' if 'cao cấp' in suffix else ''})
        if cands:
            out.append(_compare_item(provider.MockProvider(), ing, buy, cands, ps))
    return _finish_compare(result, out, cat, today, mock=True)


def run_price_compare(job, cat):
    """Với mỗi nguyên liệu: tìm sản phẩm ở các nơi bán đã chọn (chạy song song theo từng cặp nguyên liệu và nơi bán), AI lọc đúng loại hàng,
    code chọn rẻ nhất. Kết quả ở result['compare'] và result['quotes']. Luồng con chỉ gọi mạng, không đụng cơ sở dữ liệu."""
    ps = PriceSettings.get()
    prov = provider.get_provider()
    p = job.params
    provs = compare_providers(cat, p.get('suppliers', []), p.get('domains', []))
    items = [(cat.ing[i['id']], float(i.get('buy') or 0)) for i in p.get('items', []) if i.get('id') in cat.ing]
    today = date.today().isoformat()
    tasks = [(n, k) for n in range(len(items)) for k in range(len(provs))]
    result = {'mode': 'live' if prov.live else 'mock', 'quotes': [], 'errors': [], 'total': len(tasks), 'notes': list(p.get('notes', [])),
              'compare': {'items': [], 'providers': [{'sid': s, 'label': lb, 'domain': d} for s, lb, d in provs]}}
    if not prov.live:
        return _mock_compare(result, items, provs, cat, today), prov
    budget = CallBudget(p.get('budget_calls') or 40)
    stop = threading.Event()

    def work(n, k):
        if stop.is_set():
            return 'skip', [], ''
        sid, label, domain = provs[k]
        try:
            got, why = _provider_candidates(prov, items[n][0], sid, label, domain, budget)
            return 'ok', got, why
        except provider.FatalAIError as e:
            stop.set()                                  # sai khóa hoặc hết số dư: các cặp chưa bắt đầu thì bỏ qua
            return 'fatal', [], str(e)
        except provider.AIError as e:
            return 'err', [], str(e)
        except Exception as e:                          # lỗi lạ ở một luồng con không được làm hỏng cả lượt
            return 'err', [], f'Lỗi không mong đợi: {type(e).__name__}'

    results = {}
    with ThreadPoolExecutor(max_workers=max(1, min(COMPARE_WORKERS, len(tasks)))) as ex:
        futures = {ex.submit(work, n, k): (n, k) for n, k in tasks}
        for done, f in enumerate(as_completed(futures), 1):
            results[futures[f]] = f.result()
            job.params = {**job.params, 'progress': [done, len(tasks)]}
            job.save(update_fields=['params'])

    per_item = {}
    for n, (ing, buy) in enumerate(items):
        cands = []
        for k, (sid, label, domain) in enumerate(provs):
            kind, got, why = results.get((n, k), ('skip', [], ''))
            if kind in ('fatal', 'err'):
                result['errors'].append(f'{ing["name"]} · {label}: {why}')
            elif kind == 'ok':
                cands += got
                if not got:
                    result['errors'].append(f'{ing["name"]} · {label}: {why}.')
        if cands:
            per_item[n] = cands
        elif not stop.is_set():
            result['errors'].append(f'{ing["name"]}: không có sản phẩm nào dùng được ở các nơi đã chọn.')

    def judge(n):
        try:
            return n, _compare_item(prov, items[n][0], items[n][1], per_item[n], ps), None
        except provider.FatalAIError as e:
            stop.set()
            return n, None, f'{items[n][0]["name"]}: {e}'
        except provider.AIError as e:
            return n, None, f'{items[n][0]["name"]}: {e}'

    done_items = {}
    if per_item:
        with ThreadPoolExecutor(max_workers=max(1, min(COMPARE_WORKERS, len(per_item)))) as ex:
            for n, item, err in ex.map(judge, list(per_item)):
                if item is not None:
                    done_items[n] = item
                if err:
                    result['errors'].append(err)
    return _finish_compare(result, [done_items[n] for n in sorted(done_items)], cat, today, mock=False), prov


def start_plan_compare(user, record, sup_ids, own=False, n=None, cat=None):
    """Khởi chạy việc so sánh sản phẩm cho danh sách đi chợ của một thực đơn. Dùng cho nút bấm ở tab Đi chợ và cho chế độ AI tự chạy
    ngay sau khi lập thực đơn. Trả {'job': AIJob} hoặc {'notice': lý do không chạy, 'upgrade': có nên mời nâng cấp}.
    Thực đơn này đang có một lượt so sánh chạy dở thì trả lại chính lượt đó (không chạy trùng, không tốn thêm lượt AI)."""
    from apps.planner import services as plan_services      # nhập muộn để tránh vòng nhập giữa hai app
    fail_stale_jobs()
    running = AIJob.objects.filter(user=user, kind='price_compare', status__in=('queued', 'running'), params__plan=record.pk).first()
    if running is not None:
        return {'job': running, 'reused': True}
    cat = cat or get_catalog()
    premium = usage.profile_of(user).is_premium
    q = usage.quota(user, 'ai_lookup')
    if not q.ok:
        return {'notice': q.message, 'upgrade': not premium}
    rep = plan_services.report_for(record)
    if not rep.get('ev'):
        return {'notice': 'Thực đơn này chưa có danh sách đi chợ.'}
    max_items, max_provs = COMPARE_LIMITS['premium' if premium else 'free']
    notes = []
    try:
        n = int(n or max_items)
    except (TypeError, ValueError):
        n = max_items
    if n > max_items:
        notes.append(f'Gói hiện tại so sánh tối đa {max_items} món mỗi lượt.')
    items = sorted([r for r in rep['ev']['shop'] if r['buy'] > 0], key=lambda r: -r['cost'])[:max(1, min(n, max_items))]
    sups = [s for s in dict.fromkeys(sup_ids) if s in cat.sup and cat.sup[s]['site']]
    domains = user_domains(user, 'price') if own else []
    provs = compare_providers(cat, sups, domains)
    if not items or not provs:
        return {'notice': 'Chọn ít nhất một nơi bán, và thực đơn cần có món phải mua.'}
    if len(provs) > max_provs:
        notes.append(f'Gói hiện tại so sánh tối đa {max_provs} nơi bán, đã bỏ: {", ".join(p[1] for p in provs[max_provs:])}.')
        provs = provs[:max_provs]
    budget = min(len(items) * len(provs) * CALLS_PER_TASK, MAX_CALLS)
    params = {'items': [{'id': r['id'], 'buy': r['buy']} for r in items], 'suppliers': [p[0] for p in provs if p[0]], 'domains': [p[2] for p in provs if not p[0]],
              'plan': record.pk, 'budget_calls': budget, 'apply_mode': 'none', 'notes': notes}
    job = start_job(user, 'price_compare', params, lambda j: run_price_compare(j, cat))
    usage.record(user, 'ai_lookup')
    return {'job': job}


# --------------------------------------------------------------------------- 2. Nhập công thức từ web
RECIPE_SYSTEM = ('Bạn trích xuất MỘT công thức nấu ăn từ nội dung trang web, cho 1 khẩu phần. Chỉ dùng thông tin trong văn bản. '
                 'Trả về JSON: {"found": true|false, "name": "tên món", "group": "man|rau|tb|sang|nhe", "steps": "các bước ngắn gọn", '
                 '"ingredients": [{"name": "tên nguyên liệu", "qty": số, "unit": "g|kg|ml|lít|quả|cái|muỗng"}]}. '
                 'group: man = món mặn, rau = rau/canh, tb = tinh bột, sang = bữa sáng một món, nhe = ăn nhẹ.')
SPICE_WORDS = ('muối', 'tiêu', 'đường', 'bột ngọt', 'hạt nêm', 'nước', 'ớt', 'chanh', 'dầu', 'mắm', 'tương', 'tỏi', 'hành', 'sả', 'gừng', 'rau thơm', 'ngò', 'mì chính')


def src_of(codes):
    heo = {'thit_ba_roi', 'thit_nac_vai', 'thit_xay', 'suon_non'}
    for c in codes:
        if c in heo:
            return 'heo'
        if c in ('uc_ga', 'dui_ga'):
            return 'ga'
        if c == 'thit_bo':
            return 'bo'
        if c.startswith('ca_'):
            return 'ca'
        if c in ('tom_the', 'muc'):
            return 'haisan'
        if c == 'trung_ga':
            return 'trung'
        if c in ('dau_hu', 'dau_xanh', 'dau_phong'):
            return 'dau'
    return '-'


# Rau, quả, rau thơm nguyên cây: không thuộc nhóm dị ứng nào hệ thống theo dõi, nên thiếu trong danh mục thì bỏ qua được (ghi chú cho người dùng) thay vì từ chối cả món.
MINOR_PRODUCE = ('dứa', 'thơm', 'khóm', 'đậu bắp', 'ngò gai', 'ngò om', 'rau om', 'bạc hà', 'rau răm', 'húng', 'tía tô', 'kinh giới', 'rau mùi', 'lá chanh',
                 'lá lốt', 'cần tây', 'rau thơm', 'cốt me', 'me chua', 'nước me', 'me vắt')


def accent_conflict(name, ing_name):
    """Tên AI đọc ra và tên nguyên liệu trong danh mục trùng khi bỏ dấu nhưng KHÁC dấu, và không có từ nào trùng cả dấu: đó là khớp nhầm
    (đậu bắp với dầu ăn, me chua với mè rang). Tên không dấu nào thì không đủ căn cứ để kết luận, trả False."""
    if name == strip(name):
        return False
    a, b = re.findall(r'\w+', name.lower()), re.findall(r'\w+', ing_name.lower())
    exact = any(x == y for x in a for y in b)
    loose = any(x != y and strip(x) == strip(y) for x in a for y in b)
    return loose and not exact


def is_minor_produce(name):
    n = name.lower()
    return any(w in n for w in MINOR_PRODUCE)


def _is_spice(name):
    """Gia vị: khớp nguyên TỪ (không khớp chuỗi con, nếu không "bột năng" sẽ dính "ớt"). Tên có dấu thì so có dấu (đậu không phải dầu), tên không dấu thì so không dấu."""
    low = name.lower()
    words = [strip(x) for x in SPICE_WORDS] if low == strip(low) else SPICE_WORDS
    return any(re.search(rf'(?<!\w){re.escape(w)}(?!\w)', low) for w in words)


def blocking_missing(unmapped):
    """Nguyên liệu chính chưa có trong danh mục: không phải gia vị và không phải rau quả phụ. Có một cái là không nhận món."""
    return [u for u in unmapped if not _is_spice(u) and not is_minor_produce(u)]


def record_missing(names, query):
    """Ghi lại nguyên liệu mà người dùng cần nhưng danh mục chưa có, để quản trị biết nên bổ sung gì (xem ở trang quản trị)."""
    from django.db.models import F
    for raw in names:
        key = ' '.join(raw.lower().split())[:80]
        if not key:
            continue
        row, created = MissingIngredient.objects.get_or_create(name=key, defaults={'last_query': query[:120]})
        if not created:
            MissingIngredient.objects.filter(pk=row.pk).update(hits=F('hits') + 1, last_query=query[:120])


def map_recipe(data, cat, parser):
    """Khớp nguyên liệu của công thức vào danh mục. Trả (items, unmapped, error)."""
    items, unmapped = [], []
    for row in data.get('ingredients') or []:
        name = str(row.get('name') or '')
        al = parser.find_alias(name)
        if al and (accent_conflict(name, cat.ing[al['id']]['name']) or name.strip().lower() == 'me'):
            al = None                                   # khớp nhầm do bỏ dấu (đậu bắp thành dầu ăn, me chua thành mè): coi như chưa có trong danh mục
        if not al:
            unmapped.append(name)
            continue
        n, unit, half = parser.parse_qty(f"{row.get('qty') or ''} {row.get('unit') or ''}")
        if n is None:
            n = float(row.get('qty') or 1) if str(row.get('qty') or '').replace('.', '', 1).isdigit() else None
        q, _est = parser.to_base(al['id'], n, unit, half)
        if q > 0:
            items.append([al['id'], q])
    real_missing = blocking_missing(unmapped)
    if not items:
        return [], unmapped, 'Không nguyên liệu nào khớp danh mục.'
    if real_missing:
        return items, unmapped, ('Món này cần ' + ', '.join(real_missing[:4]) + ' mà danh mục chưa có, nên chưa thêm vào thực đơn được (để không bỏ sót dị ứng). '
                                 'Đã ghi lại để quản trị bổ sung; bạn thử món khác hoặc quay lại sau.')
    return items, unmapped, ''


def run_recipe_import(job, cat, user):
    prov = provider.get_provider()
    query = (job.params.get('query') or '').strip()[:120]
    result = {'mode': 'live' if prov.live else 'mock', 'recipes': [], 'errors': []}
    parser = Parser(cat)
    if not prov.live:
        # Công thức mẫu dựng từ chính danh mục, để thấy luồng "tìm → khớp nguyên liệu → chờ duyệt"
        items = [['ca_basa', 130], ['ca_chua', 80], ['hanh_la', 5], ['nuoc_mam', 8], ['dau_an', 6]]
        result['recipes'].append({'name': f'Cá basa nấu cà chua (mẫu cho "{query or "món cá"}")', 'grp': 'man', 'steps': 'Phi hành, xào cà chua, cho cá và nước mắm, nấu nhỏ lửa 15 phút.',
                                  'items': items, 'url': '', 'title': 'Công thức mẫu (chưa có khóa AI)', 'mock': True, 'error': ''})
        return result, prov
    domains = user_domains(user, 'recipe')
    hits = prov.search(f'công thức nấu {query}', limit=5, ori_question=query, domains=domains or None)
    if domains:
        hits = [h for h in hits if provider.domain_ok(h.url, domains)]
    for h in hits[:2]:
        try:
            page = prov.fetch(h.url)
            data = prov.chat_json([{'role': 'system', 'content': RECIPE_SYSTEM}, {'role': 'user', 'content': f'Trang: {page.url}\nNội dung:\n{page.text}'}], max_tokens=700)
            if not data.get('found') or data.get('group') not in ('man', 'rau', 'tb', 'sang', 'nhe'):
                result['errors'].append(f'{h.url}: không có công thức dùng được.')
                continue
            items, unmapped, err = map_recipe(data, cat, parser)
            if err and items:
                record_missing(blocking_missing(unmapped), query)
            result['recipes'].append({'name': str(data.get('name') or query)[:120], 'grp': data['group'], 'steps': str(data.get('steps') or '')[:1500], 'items': items,
                                      'url': page.url, 'title': page.title or h.title, 'mock': False, 'error': err, 'unmapped': unmapped[:8]})
        except provider.AIError as e:
            result['errors'].append(f'{h.url}: {e}')
    return result, prov


def save_recipe(user, rec):
    """Tạo món ở trạng thái chờ duyệt; engine chỉ dùng món đã duyệt."""
    if rec.get('error') or not rec.get('items'):
        return None
    code = 'ai_' + re.sub(r'[^a-z0-9]+', '_', strip(rec['name'].lower())).strip('_')[:28] + '_' + uuid.uuid4().hex[:4]
    dish = Dish.objects.create(code=code, name=rec['name'], grp=rec['grp'], src=src_of([i[0] for i in rec['items']]), steps=rec['steps'],
                               status='pending', source_url=rec.get('url', '')[:200], source_title=(rec.get('title') or '')[:200], imported_by=user,
                               order=1000 + Dish.objects.count())
    DishItem.objects.bulk_create([DishItem(dish=dish, ingredient=Ingredient.objects.get(code=c), qty=q, order=i) for i, (c, q) in enumerate(rec['items'])])
    return dish


# --------------------------------------------------------------------------- 3. Hiểu nguyên liệu gõ tay (phần luật không hiểu)
PANTRY_SYSTEM = ('Bạn giúp nhận diện nguyên liệu trong câu người dùng gõ. Chỉ chọn ingredient_id trong danh sách được cho. '
                 'Trả về JSON: {"items": [{"segment": "đoạn gốc", "ingredient_id": "...", "qty": số, "unit": "g|kg|ml|lít|quả|cái|bó|gói|hộp"}]}. '
                 'Đoạn nào không chắc thì bỏ, không đoán.')


def pantry_fallback(user, unknown, cat):
    """Đưa các đoạn bộ luật không hiểu cho AI (nếu có khóa và còn lượt). Trả (danh sách thêm, đoạn vẫn chưa hiểu)."""
    if not provider.is_live() or not unknown or not usage.quota(user, 'ai_chat').ok:
        return [], unknown
    prov = provider.get_provider()
    try:
        ids = '; '.join(f'{i["id"]}={i["name"]}' for i in cat.ing.values())
        data = prov.chat_json([{'role': 'system', 'content': PANTRY_SYSTEM},
                               {'role': 'user', 'content': f'Danh sách: {ids}\nCác đoạn: {" | ".join(unknown)}'}], max_tokens=500)
    except provider.AIError:
        return [], unknown
    usage.record(user, 'ai_chat')
    parser = Parser(cat)
    out, got = [], set()
    for row in data.get('items') or []:
        iid = row.get('ingredient_id')
        if iid not in cat.ing:
            continue
        n, unit, half = parser.parse_qty(f"{row.get('qty') or ''} {row.get('unit') or ''}")
        q, _e = parser.to_base(iid, n, unit, half)
        if q > 0:
            out.append({'id': iid, 'q': q, 'est': True, 'guess': True, 'src': [str(row.get('segment') or '')]})
            got.add(str(row.get('segment') or ''))
    return out, [u for u in unknown if u not in got]


# --------------------------------------------------------------------------- 4. Giải thích thực đơn (bám số liệu của engine)
def explain_bullets(vm, cat):
    if not vm.get('days'):
        return []
    s, n = vm['stats'], vm['nut']
    out = []
    out.append(f'Tiền đi chợ {fmt.vnd(s["purchase"])} so với ngân sách {fmt.vnd(s["budget"])}: ' + (f'còn dư {fmt.vnd(s["left"])}.' if s['left'] >= 0 else f'vượt {fmt.vnd(-s["left"])}, trong mức sai số cho phép.'))
    out.append(f'Năng lượng trung bình {fmt.num(n["avg"]["k"])} kcal mỗi người mỗi ngày, mục tiêu {fmt.num(n["target"]["k"])} kcal; đạm {fmt.num(n["avg"]["p"], 1)} g trên mức cần {fmt.num(n["target"]["p"], 1)} g.')
    if vm['allergy_names']:
        extra = f', trong đó {vm["hidden_hits"]} món bị loại vì chứa dị ứng ẩn (ví dụ dầu hào có hải sản)' if vm['hidden_hits'] else ''
        out.append(f'Đã loại {vm["removed_count"]} món theo dị ứng {", ".join(vm["allergy_names"])}{extra}.')
    if s['free'] > 0:
        out.append(f'Dùng đồ có sẵn trong tủ lạnh trị giá {fmt.vnd(s["free"])}, đồ sắp hết hạn được nấu trước.')
    out.append(f'Thực đơn dùng {s["distinct"]} món khác nhau trong {s["dishes_total"]} món an toàn để tránh lặp.')
    best = vm['prov']['single']
    out.append(f'Mua ở {best["name"]} rẻ nhất: {fmt.vnd(best["total"])} gồm phí giao.')
    return out


def numbers_in(text):
    return {re.sub(r'[.,]', '', t) for t in re.findall(r'\d[\d.,]*', text or '')}


def explain(user, vm, cat):
    """Trả (các dòng giải thích, đã dùng AI diễn đạt lại hay chưa). AI chỉ được dùng số đã có trong các dòng gốc."""
    base = explain_bullets(vm, cat)
    if not base or not provider.is_live() or not usage.quota(user, 'ai_chat').ok:
        return base, False
    prov = provider.get_provider()
    try:
        text = prov.chat([{'role': 'system', 'content': 'Diễn đạt lại các ý sau thành 4 đến 6 gạch đầu dòng tiếng Việt ngắn, dễ hiểu cho người nội trợ. '
                           'Giữ NGUYÊN mọi con số, không thêm số mới, không thêm lời khuyên y tế.'}, {'role': 'user', 'content': '\n'.join(base)}], max_tokens=500)
    except provider.AIError:
        return base, False
    usage.record(user, 'ai_chat')
    allowed = numbers_in('\n'.join(base)) | {str(i) for i in range(0, 32)}
    if not numbers_in(text) <= allowed:
        return base, False                 # AI thêm số lạ: bỏ, dùng bản gốc
    lines = [re.sub(r'^[\-\*•\d.\s]+', '', ln).strip() for ln in text.splitlines() if ln.strip()]
    return (lines or base), True


# --------------------------------------------------------------------------- 5. Trợ lý hỏi đáp
CHAT_SYSTEM = ('Bạn là trợ lý nấu ăn và đi chợ của Vị và Ví. Trả lời ngắn gọn bằng tiếng Việt, chỉ dựa trên "Nội dung đã đọc" và "Thông tin thực đơn". '
               'Không đưa lời khuyên y tế hay dinh dưỡng điều trị; gặp câu hỏi về bệnh, thai kỳ, trẻ em thì khuyên gặp bác sĩ. '
               'Không bịa số liệu. Trả về JSON: {"answer": "...", "sources": ["url đã đọc"]}.')


def plan_facts(user):
    p = user.plans.filter(status='ok').first()
    if not p:
        return ''
    return f'Thực đơn gần nhất: {p.days} ngày, {p.people} người, ngân sách {p.budget} đ, tiền đi chợ {round(p.purchase or 0)} đ.'


def local_answer(text, cat, user):
    """Trả lời bằng dữ liệu của hệ thống khi không có AI: hạn dùng, giá, thực đơn. Mọi câu đều nêu nguồn là bảng dữ liệu nội bộ."""
    parser = Parser(cat)
    low = text.lower()
    al = parser.find_alias(text)
    src = [{'url': '', 'title': 'Bảng hạn dùng và giá của hệ thống'}]
    if al and re.search(r'bảo quản|để được|hạn|bao lâu|giữ', low):
        ing = cat.ing[al['id']]
        st = cat.storage[ing['store']]
        days = [f'{cat.loc_label[k]} {st[k]} ngày' for k in ('kho', 'mat', 'dong') if st.get(k) is not None]
        return f'{ing["name"]}: {"; ".join(days)}. {st["tip"]}', src
    if al and re.search(r'giá|bao nhiêu|rẻ|mua ở đâu', low):
        ing = cat.ing[al['id']]
        pr = min(ing['prices'].items(), key=lambda kv: kv[1])
        meta = ing.get('meta', {}).get(pr[0], {})
        days = ing['upd'].get(pr[0], 0)
        return (f'{ing["name"]}: rẻ nhất ở {cat.sup[pr[0]]["name"]}, khoảng {fmt.vnd(pr[1])}/{fmt.per_unit(ing)}, cập nhật '
                f'{"hôm nay" if days == 0 else f"{days} ngày trước"}{" (dữ liệu mô phỏng)" if meta.get("kind", "seed") == "seed" else ""}.'), src
    if re.search(r'thực đơn|ngân sách|kcal|calo|đi chợ', low):
        f = plan_facts(user)
        return (f + ' Mở trang Lập thực đơn để xem chi tiết và đổi món.') if f else 'Bạn chưa có thực đơn nào. Mở trang Lập thực đơn để bắt đầu.', src
    return ('Mình trả lời được các câu về hạn dùng và cách bảo quản nguyên liệu, giá ở các nơi bán, và thực đơn gần nhất của bạn. '
            'Ví dụ: "Rau muống bảo quản được bao lâu?", "Giá thịt ba rọi ở đâu rẻ?". Câu về sức khỏe, bệnh, thai kỳ hay trẻ em thì nên hỏi bác sĩ hoặc chuyên gia dinh dưỡng.'), []


def chat(user, text, cat):
    """Xử lý một câu hỏi: sàng lọc sức khỏe → (AI có nguồn | trả lời nội bộ). Lưu lại lượt hội thoại."""
    text = (text or '').strip()[:500]
    if not text:
        return None
    ChatTurn.objects.create(user=user, role='user', content=text)
    flags = safety.triage(text)
    if flags:
        ans = ChatTurn.objects.create(user=user, role='assistant', content=safety.refusal_text(flags), refused=True)
        return ans
    q = usage.quota(user, 'ai_chat')
    answer, sources = None, []
    if provider.is_live() and q.ok and usage.profile_of(user).limits['ai_assistant']:
        prov = provider.get_provider()
        try:
            domains = user_domains(user, 'recipe')
            hits = prov.search(text + ' nấu ăn', limit=4, ori_question=text, domains=domains or None)
            read = []
            for h in hits[:2]:
                if domains and not provider.domain_ok(h.url, domains):
                    continue
                read.append(prov.fetch(h.url, max_chars=5000))
            body = '\n\n'.join(f'[{p.url}]\n{p.text}' for p in read)
            data = prov.chat_json([{'role': 'system', 'content': CHAT_SYSTEM},
                                   {'role': 'user', 'content': f'Thông tin thực đơn: {plan_facts(user) or "chưa có"}\nNội dung đã đọc:\n{body or "(không có)"}\nCâu hỏi: {text}'}], max_tokens=600)
            answer = str(data.get('answer') or '')
            urls = {p.url for p in read}
            sources = [{'url': u, 'title': next((p.title for p in read if p.url == u), '')} for u in (data.get('sources') or []) if u in urls]
            if not sources and read:
                sources = [{'url': read[0].url, 'title': read[0].title}]
            if safety.triage(answer):
                answer, sources = safety.refusal_text(safety.triage(answer)), []
            usage.record(user, 'ai_chat')
        except provider.AIError as e:
            answer = None
            sources = []
            fallback_note = f' ({e})'
        else:
            fallback_note = ''
    else:
        fallback_note = ''
    if not answer:
        answer, sources = local_answer(text, cat, user)
        answer += fallback_note
        if not provider.is_live():
            answer += '\n(Chế độ dữ liệu mẫu: chưa có khóa AI nên trả lời bằng bảng dữ liệu của hệ thống.)'
        elif not usage.profile_of(user).limits['ai_assistant']:
            answer += '\n(Trợ lý AI tìm web có trích dẫn dành cho Premium.)'
    return ChatTurn.objects.create(user=user, role='assistant', content=answer, sources=sources)
