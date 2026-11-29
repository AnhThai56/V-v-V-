"""Kết nối AI: DeepSeek (trò chuyện, Search, Fetch) và Tavily (Search, Extract), ghép thành một bộ tìm kiếm có dự phòng.

Viết theo tài liệu chính thức.
DeepSeek (api-docs.deepseek.com, Search & Fetch / Models & Pricing):
- Search:  POST {base}/v1/tools/search  {query (1–128 ký tự, hỗ trợ site:), count (1–50), ori_question, need_content}
           → {results: [{title, url, snippet, summary, content, rerank_score, authority, date, ...}]}
- Fetch:   POST {base}/v1/tools/fetch   {url}  → {title, content (Markdown)}
- Lỗi:     400 sai yêu cầu · 401 sai khóa · 402 hết số dư · 403/404 (Fetch) trang không lấy được · 408/429/5xx chờ rồi thử lại
- Giá:     Search và Fetch 0,75 USD mỗi 1.000 yêu cầu thành công (kết quả rỗng và lỗi không tính tiền)
- Model:   deepseek-flash (mặc định, rẻ) hoặc deepseek-v4-pro; chế độ suy nghĩ bật sẵn nên tắt khi chỉ trích xuất dữ liệu
- JSON:    response_format json_object, prompt phải có chữ "json" và ví dụ; nội dung có thể rỗng nên thử lại một lần
Tavily (docs.tavily.com):
- Search:  POST {base}/search   {query, search_depth basic|advanced, max_results, include_domains, include_raw_content, ...}
           → {results: [{title, url, content, score}]}      Authorization: Bearer <khóa>
- Extract: POST {base}/extract  {urls, extract_depth basic|advanced, format markdown|text}
           → {results: [{url, raw_content}], failed_results: [{url, error}]}
- Lỗi:     400/422 sai yêu cầu · 401 sai khóa · 429 quá nhanh (Retry-After) · 432 hết hạn mức gói · 433 hết hạn mức trả theo dùng · 5xx
- Giá:     1 credit mỗi Search basic (2 nếu advanced); Extract: 5 URL lấy được = 1 credit (basic) hoặc 2 (advanced), URL lỗi không tính;
           trả theo dùng 0,008 USD mỗi credit, gói Free 1.000 credit mỗi tháng

Khóa API chỉ đọc từ biến môi trường (DEEPSEEK_API_KEY, TAVILY_API_KEY, file .env), không bao giờ ghi vào mã hay log.
DeepSeek luôn là mô hình trích xuất. Không có khóa DeepSeek (hoặc AI_PROVIDER=mock) thì dùng MockProvider: kết quả mẫu có nhãn rõ,
chạy được khi không có mạng. Tavily chỉ thay phần tìm và đọc trang; chọn công cụ ở Quản lý giá → Nguồn và cài đặt.
Chạy `python manage.py ai_check` để thử các khóa và xem dạng trả về thật.
"""
import json
import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx
from django.conf import settings

# Giá niêm yết (USD), dùng để ước tính chi phí; kiểm tra lại trang giá của DeepSeek và Tavily khi đổi.
PRICE_PER_SEARCH = 0.75 / 1000
PRICE_PER_FETCH = 0.75 / 1000
PRICE_IN_PER_TOKEN = 0.3 / 1_000_000       # deepseek-flash, giờ cao điểm, không trúng bộ nhớ đệm (mức cao nhất)
PRICE_OUT_PER_TOKEN = 1.2 / 1_000_000
TAVILY_PRICE_PER_CREDIT = 0.008            # trả theo dùng; gói tháng rẻ hơn (0,0075 đến 0,005)
TAVILY_SEARCH_CREDITS = {'basic': 1, 'advanced': 2}
TAVILY_EXTRACT_CREDITS_PER_URL = {'basic': 1 / 5, 'advanced': 2 / 5}


def estimate_cost(search_calls=0, fetch_calls=0, tokens_in=0, tokens_out=0):
    """Chi phí DeepSeek (Search, Fetch, token)."""
    return search_calls * PRICE_PER_SEARCH + fetch_calls * PRICE_PER_FETCH + tokens_in * PRICE_IN_PER_TOKEN + tokens_out * PRICE_OUT_PER_TOKEN


# Ước lượng cho một mục tìm giá, trường hợp xấu nhất: 1 lần tìm, 2 trang đọc, 2 lần hỏi mô hình (~4.000 token vào, 200 ra)
COST_PER_PRICE_ITEM = estimate_cost(1, 2, 2 * 4000, 2 * 200)
COST_PER_PRICE_ITEM_TAVILY = TAVILY_SEARCH_CREDITS['basic'] * TAVILY_PRICE_PER_CREDIT + 2 * TAVILY_EXTRACT_CREDITS_PER_URL['basic'] * TAVILY_PRICE_PER_CREDIT \
    + estimate_cost(0, 0, 2 * 4000, 2 * 200)


class AIError(Exception):
    pass


class FatalAIError(AIError):
    """Sai khóa hoặc hết số dư/hạn mức: công cụ đó không dùng được nữa trong lượt này."""


class PageError(AIError):
    """Không lấy được một trang (bị chặn, không có nội dung): bỏ trang đó, thử trang khác."""


@dataclass
class Usage:
    """Số lần gọi thành công (chỉ những lần bị tính tiền) và token, tổng và theo từng công cụ."""
    tokens_in: int = 0
    tokens_out: int = 0
    search_calls: int = 0          # tổng số lần tìm của mọi công cụ
    fetch_calls: int = 0           # tổng số trang đọc của mọi công cụ
    ds_search: int = 0
    ds_fetch: int = 0
    tv_search: float = 0           # số credit Tavily đã dùng cho Search
    tv_extract: float = 0          # số credit Tavily đã dùng cho Extract
    engines: dict = field(default_factory=dict)

    def note(self, engine, kind):
        self.engines.setdefault(engine, {'search': 0, 'fetch': 0})[kind] += 1

    def cost(self):
        return (estimate_cost(self.ds_search, self.ds_fetch, self.tokens_in, self.tokens_out)
                + (self.tv_search + self.tv_extract) * TAVILY_PRICE_PER_CREDIT)

    def engines_label(self):
        names = {'tavily': 'Tavily', 'deepseek': 'DeepSeek'}
        return ' + '.join(f'{names.get(e, e)} {c["search"]} tìm/{c["fetch"]} trang' for e, c in self.engines.items())[:60]


@dataclass
class Page:
    url: str
    title: str = ''
    text: str = ''
    snippet: str = ''
    summary: str = ''
    score: float = 0.0
    authority: int = -1
    date: str = ''
    engine: str = ''
    mock: bool = False


def is_live():
    return bool(settings.DEEPSEEK_API_KEY) and settings.AI_PROVIDER != 'mock'


def host_of(url):
    return (urlparse(url).hostname or '').lower().removeprefix('www.')


def domain_ok(url, domains):
    """URL phải thuộc một trong các tên miền cho phép (kể cả tên miền con)."""
    h = host_of(url)
    return any(h == d or h.endswith('.' + d) for d in domains)


_fetch_clock = {}
_fetch_lock = threading.Lock()
FETCH_GAP = 0.3          # giây giữa hai lần đọc cùng một tên miền (cả hai dịch vụ giới hạn QPS theo tên miền)


def _throttle(host):
    with _fetch_lock:
        wait = _fetch_clock.get(host, 0) + FETCH_GAP - time.monotonic()
        _fetch_clock[host] = time.monotonic() + max(wait, 0)
    if wait > 0:
        time.sleep(wait)


def _json_post(url, headers, payload, timeout, retry_after=False):
    """POST có thử lại: 408, 429, 5xx và lỗi mạng (các lệnh này chỉ đọc) thử tối đa 3 lần; trả (mã, dữ liệu JSON hoặc None)."""
    last = None
    for attempt in range(3):
        try:
            r = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        except httpx.HTTPError as e:
            last = (0, f'Không kết nối được ({type(e).__name__}).')
        else:
            code = r.status_code
            try:
                data = r.json()
            except ValueError:
                data = None
            if code == 200:
                return 200, data
            if code in (408, 429) or code >= 500:
                last = (code, '')
                if attempt < 2:
                    wait = 1.0 + 1.5 * attempt
                    if retry_after:
                        try:
                            wait = max(wait, min(float(getattr(r, 'headers', {}).get('Retry-After', 0)), 10))
                        except (TypeError, ValueError):
                            pass
                    time.sleep(wait)
                continue
            return code, data
        if attempt < 2:
            time.sleep(1.0 + 1.5 * attempt)
    return last


def _err_text(data):
    """Lấy câu báo lỗi từ kiểu OpenAI ({"error": {"message"}}) hoặc kiểu Tavily ({"detail": {"error"}})."""
    try:
        if isinstance(data, dict):
            if isinstance(data.get('error'), dict):
                return str(data['error'].get('message', ''))[:160]
            d = data.get('detail')
            if isinstance(d, dict):
                return str(d.get('error', ''))[:160]
            if isinstance(d, list) and d:
                return str(d[0].get('msg', ''))[:160]
    except (AttributeError, TypeError):
        pass
    return ''


class DeepSeek:
    engine = 'deepseek'

    def __init__(self, usage=None):
        self.base = settings.DEEPSEEK_BASE_URL.rstrip('/')
        self.model = settings.DEEPSEEK_MODEL
        self.timeout = settings.AI_TIMEOUT_SECONDS
        self.usage = usage or Usage()
        self.live = True

    def _headers(self):
        return {'Authorization': f'Bearer {settings.DEEPSEEK_API_KEY}', 'Content-Type': 'application/json'}

    def _post(self, path, payload, fetch=False):
        code, data = _json_post(self.base + path, self._headers(), payload, self.timeout)
        if code == 200:
            if data is None:
                raise AIError('DeepSeek trả dữ liệu không đọc được.')
            return data
        msg = _err_text(data)
        if code == 401:
            raise FatalAIError('DeepSeek từ chối khóa API (kiểm tra DEEPSEEK_API_KEY).')
        if code == 402:
            raise FatalAIError('Tài khoản DeepSeek hết số dư, hãy nạp thêm.')
        if fetch and code in (403, 404):
            raise PageError(f'Không đọc được trang ({code}).')
        if code in (0, 408, 429) or code >= 500:
            raise AIError((msg or 'DeepSeek tạm thời lỗi hoặc giới hạn tốc độ') + f' ({code}).' if code else (msg or 'Không kết nối được DeepSeek.'))
        raise AIError(f'DeepSeek báo lỗi {code}{": " + msg if msg else ""}.')

    def chat(self, messages, json_mode=False, temperature=0.2, max_tokens=900, think=False):
        payload = {'model': self.model, 'messages': messages, 'max_tokens': max_tokens, 'stream': False}
        if not think:
            payload['thinking'] = {'type': 'disabled'}          # chỉ trích xuất dữ liệu: bỏ chuỗi suy nghĩ cho nhanh và rẻ
            payload['temperature'] = temperature
        if json_mode:
            payload['response_format'] = {'type': 'json_object'}
        data = self._post('/chat/completions', payload)
        try:
            text = data['choices'][0]['message']['content'] or ''
        except (KeyError, IndexError, TypeError) as e:
            raise AIError('DeepSeek trả về cấu trúc lạ.') from e
        u = data.get('usage') or {}
        self.usage.tokens_in += int(u.get('prompt_tokens') or 0)
        self.usage.tokens_out += int(u.get('completion_tokens') or 0)
        return text

    def chat_json(self, messages, **kw):
        """Chế độ JSON của DeepSeek: prompt phải có chữ "json"; nội dung có thể rỗng nên thử lại một lần."""
        if not any('json' in (m.get('content') or '').lower() for m in messages):
            messages = messages + [{'role': 'user', 'content': 'Trả lời bằng json.'}]
        for attempt in range(2):
            text = self.chat(messages, json_mode=True, **kw)
            if text.strip():
                return parse_json(text)
        raise AIError('Mô hình trả về nội dung rỗng.')

    def search(self, query, limit=5, need_content=False, ori_question=None, domains=None):
        q = query.strip()
        if domains:                                           # DeepSeek giới hạn tên miền bằng toán tử site:
            q = f'{q} ' + ' OR '.join(f'site:{d}' for d in domains)
        payload = {'query': q[:128], 'count': max(1, min(int(limit), 50)), 'need_content': bool(need_content)}
        if ori_question:
            payload['ori_question'] = ori_question.strip()[:128]
        data = self._post(getattr(settings, 'DEEPSEEK_SEARCH_PATH', '/v1/tools/search'), payload)
        rows = data.get('results') if isinstance(data, dict) else None
        out = []
        for r in rows or []:
            if not isinstance(r, dict):
                continue
            url = r.get('url') or ''
            if url.startswith('http'):
                out.append(Page(url=url, title=(r.get('title') or '')[:200], snippet=(r.get('snippet') or '')[:300], summary=(r.get('summary') or '')[:900],
                                text=r.get('content') or '', score=float(r.get('rerank_score') or 0), authority=int(r.get('authority') if r.get('authority') is not None else -1),
                                date=r.get('date') or '', engine=self.engine))
        if out:                                    # kết quả rỗng không bị tính tiền
            self.usage.search_calls += 1
            self.usage.ds_search += 1
            self.usage.note(self.engine, 'search')
        return out

    def fetch(self, url, max_chars=None):
        if len(url) > 8192:
            raise PageError('Đường dẫn quá dài.')
        _throttle(host_of(url))
        data = self._post(getattr(settings, 'DEEPSEEK_FETCH_PATH', '/v1/tools/fetch'), {'url': url}, fetch=True)
        text = (data.get('content') or '') if isinstance(data, dict) else ''
        if not text.strip():
            raise PageError('Trang không có nội dung đọc được.')
        self.usage.fetch_calls += 1
        self.usage.ds_fetch += 1
        self.usage.note(self.engine, 'fetch')
        return Page(url=url, title=(data.get('title') or '')[:200], text=text[: (max_chars or settings.AI_MAX_FETCH_CHARS)], engine=self.engine)


class Tavily:
    """Tavily Search (giới hạn tên miền bằng include_domains) và Extract (lấy nội dung trang dạng Markdown)."""
    engine = 'tavily'

    def __init__(self, usage=None):
        self.base = (getattr(settings, 'TAVILY_BASE_URL', '') or 'https://api.tavily.com').rstrip('/')
        self.timeout = settings.AI_TIMEOUT_SECONDS
        self.depth = getattr(settings, 'TAVILY_EXTRACT_DEPTH', 'basic')
        self.usage = usage or Usage()

    def _headers(self):
        return {'Authorization': f'Bearer {settings.TAVILY_API_KEY}', 'Content-Type': 'application/json'}

    def _post(self, path, payload):
        code, data = _json_post(self.base + path, self._headers(), payload, self.timeout, retry_after=True)
        if code == 200:
            if not isinstance(data, dict):
                raise AIError('Tavily trả dữ liệu không đọc được.')
            return data
        msg = _err_text(data)
        if code == 401:
            raise FatalAIError('Tavily từ chối khóa API (kiểm tra TAVILY_API_KEY).')
        if code in (432, 433):
            raise FatalAIError('Tavily đã hết hạn mức của gói' + (' (đặt thêm hạn mức trả theo dùng trên trang Tavily).' if code == 433 else '.'))
        if code in (0, 408, 429) or code >= 500:
            raise AIError((msg or 'Tavily tạm thời lỗi hoặc giới hạn tốc độ') + f' ({code}).' if code else (msg or 'Không kết nối được Tavily.'))
        raise AIError(f'Tavily báo lỗi {code}{": " + msg if msg else ""}.')

    def search(self, query, limit=5, need_content=False, ori_question=None, domains=None):
        payload = {'query': query.strip()[:400], 'search_depth': 'basic', 'max_results': max(1, min(int(limit), 20)),
                   'topic': 'general', 'include_raw_content': False}
        if domains:
            payload['include_domains'] = list(domains)[:20]
        data = self._post('/search', payload)
        out = []
        for r in data.get('results') or []:
            if isinstance(r, dict) and str(r.get('url') or '').startswith('http'):
                out.append(Page(url=r['url'], title=(r.get('title') or '')[:200], snippet=(r.get('content') or '')[:300], summary=(r.get('content') or '')[:900],
                                score=float(r.get('score') or 0), engine=self.engine))
        self.usage.tv_search += TAVILY_SEARCH_CREDITS['basic']      # mỗi Search basic tính 1 credit
        if out:
            self.usage.search_calls += 1
            self.usage.note(self.engine, 'search')
        return out

    def fetch(self, url, max_chars=None):
        if len(url) > 8192:
            raise PageError('Đường dẫn quá dài.')
        _throttle(host_of(url))
        data = self._post('/extract', {'urls': [url], 'extract_depth': self.depth, 'format': 'markdown'})
        rows = [r for r in (data.get('results') or []) if isinstance(r, dict) and (r.get('raw_content') or '').strip()]
        if not rows:
            failed = (data.get('failed_results') or [{}])[0]
            raise PageError(f'Tavily không đọc được trang ({str(failed.get("error", "không có nội dung"))[:80]}).')
        self.usage.fetch_calls += 1
        self.usage.tv_extract += TAVILY_EXTRACT_CREDITS_PER_URL.get(self.depth, 0.2)   # 5 trang lấy được = 1 credit (basic)
        self.usage.note(self.engine, 'fetch')
        return Page(url=url, title='', text=rows[0]['raw_content'][: (max_chars or settings.AI_MAX_FETCH_CHARS)], engine=self.engine)


class Hybrid:
    """DeepSeek làm mô hình trích xuất; việc tìm và đọc trang chạy qua danh sách công cụ theo thứ tự, công cụ sau là dự phòng.

    - search: dùng kết quả của công cụ đầu tiên trả được trang đúng tên miền; không có thì thử công cụ kế tiếp.
    - fetch:  ưu tiên công cụ vừa tìm ra đường dẫn đó, lỗi thì thử công cụ khác.
    - Công cụ báo sai khóa hoặc hết hạn mức bị loại cho cả lượt; hết công cụ thì báo FatalAIError.
    """
    live = True

    def __init__(self, llm, engines, usage):
        self.llm, self.engines, self.usage = llm, engines, usage
        self.dead = set()
        self._src = {}
        self._learned = {}                           # tên miền → công cụ đọc ra được giá trong lượt này
        self.alt_failed = {}                         # (tên miền, công cụ) → số lần công cụ KIA báo lỗi khi được dùng làm bản đọc lại

    def chat(self, *a, **k):
        return self.llm.chat(*a, **k)

    def chat_json(self, *a, **k):
        return self.llm.chat_json(*a, **k)

    def _alive(self):
        live = [e for e in self.engines if e.engine not in self.dead]
        if not live:
            raise FatalAIError('Mọi công cụ tìm kiếm đều không dùng được (sai khóa hoặc hết hạn mức).')
        return live

    def search(self, query, limit=5, need_content=False, ori_question=None, domains=None):
        last, clean_empty = None, False
        for e in self._alive():
            try:
                pages = e.search(query, limit=limit, need_content=need_content, ori_question=ori_question, domains=domains)
            except FatalAIError as err:
                self.dead.add(e.engine)
                last = err
                continue
            except AIError as err:
                last = err
                continue
            if domains:
                pages = [p for p in pages if domain_ok(p.url, domains)]
            if pages:
                for p in pages:
                    self._src.setdefault(p.url, e.engine)
                return pages
            clean_empty = True                       # công cụ này trả lời được nhưng không có trang đúng tên miền
        if last is not None and not clean_empty:     # mọi công cụ đều lỗi (khác với "không có kết quả")
            raise last
        return []

    def learn(self, url, engine):
        """Ghi nhớ công cụ đã đọc được nội dung có giá của trang web này, các trang sau của cùng tên miền thử công cụ đó trước."""
        self._learned[host_of(url)] = engine

    def fetch(self, url, max_chars=None, min_chars=0, skip=()):
        """Đọc trang bằng công cụ đã học là đọc tốt tên miền này, rồi công cụ đã tìm ra nó (nếu có); lỗi hoặc nội dung ngắn hơn min_chars thì thử công cụ
        khác (trừ các công cụ trong `skip`); trả bản dài nhất."""
        pref, learned = self._src.get(url), self._learned.get(host_of(url))
        order = sorted((e for e in self._alive() if e.engine not in skip), key=lambda e: (0 if e.engine == learned else 1, 0 if e.engine == pref else 1))
        last, best = PageError('Không còn công cụ nào khác để đọc trang.' if skip else 'Không đọc được trang.'), None
        for e in order:
            try:
                page = e.fetch(url, max_chars)
            except FatalAIError as err:
                self.dead.add(e.engine)
                last = err
                continue
            except AIError as err:
                last = err
                continue
            if len(page.text) >= min_chars:
                return page
            if best is None or len(page.text) > len(best.text):
                best = page
        if best is not None:
            return best
        raise last


class MockProvider:
    """Dữ liệu mẫu để demo khi không có khóa. Mọi kết quả đều mang nhãn mock và không được coi là giá thật."""
    live = False

    def __init__(self):
        self.usage = Usage()

    def chat(self, *a, **k):
        raise AIError('Chế độ mẫu: không gọi mô hình ngôn ngữ.')

    chat_json = chat

    def search(self, *a, **k):
        raise AIError('Chế độ mẫu: không tìm kiếm web.')

    def fetch(self, *a, **k):
        raise AIError('Chế độ mẫu: không đọc trang web.')


def engine_order(choice=None):
    """Thứ tự công cụ tìm kiếm theo cài đặt: 'auto' (Tavily trước nếu có khóa, DeepSeek dự phòng), 'tavily', 'deepseek'."""
    if choice is None:
        try:
            from apps.catalog.models import PriceSettings
            choice = PriceSettings.get().search_engine
        except Exception:
            choice = 'auto'
    has_t = bool(getattr(settings, 'TAVILY_API_KEY', ''))
    if choice == 'deepseek':
        return ['deepseek']
    if choice == 'tavily':
        return ['tavily'] if has_t else ['deepseek']
    return ['tavily', 'deepseek'] if has_t else ['deepseek']


def get_provider():
    if not is_live():
        return MockProvider()
    usage = Usage()
    llm = DeepSeek(usage)
    engines = [Tavily(usage) if name == 'tavily' else llm for name in engine_order()]
    return Hybrid(llm, engines, usage)


def parse_json(text):
    """Lấy đối tượng JSON từ câu trả lời của mô hình (chịu được ```json ... ``` bao quanh)."""
    t = (text or '').strip()
    m = re.search(r'```(?:json)?\s*(.*?)```', t, re.S)
    if m:
        t = m.group(1).strip()
    try:
        return json.loads(t)
    except ValueError:
        i, j = t.find('{'), t.rfind('}')
        if i >= 0 and j > i:
            try:
                return json.loads(t[i:j + 1])
            except ValueError:
                pass
    raise AIError('Mô hình không trả về JSON hợp lệ.')
