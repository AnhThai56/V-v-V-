"""Tavily theo đúng hợp đồng HTTP trong tài liệu, bộ ghép Hybrid (dự phòng giữa Tavily và DeepSeek) và thứ tự công cụ.
Không gọi mạng thật: httpx.post được giả lập."""
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.ai import provider


class Resp:
    def __init__(self, code=200, data=None, headers=None):
        self.status_code, self._data, self.headers = code, data if data is not None else {}, headers or {}

    def json(self):
        return self._data


TV = dict(TAVILY_API_KEY='tvly-test-khong-phai-khoa-that', TAVILY_BASE_URL='https://api.tavily.com', TAVILY_EXTRACT_DEPTH='basic',
          DEEPSEEK_API_KEY='sk-test', AI_PROVIDER='deepseek')


@override_settings(**TV)
class TavilyContract(SimpleTestCase):
    def setUp(self):
        self.sleep = mock.patch('apps.ai.provider.time.sleep').start()
        self.addCleanup(mock.patch.stopall)

    def test_search_request_and_response(self):
        rows = [{'title': 'Thịt ba rọi', 'url': 'https://www.bachhoaxanh.com/thit', 'content': 'Giá 145.000đ/kg', 'score': 0.91},
                {'title': 'bad', 'url': 'javascript:x'}]
        tv = provider.Tavily()
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': rows, 'response_time': 0.4})) as post:
            pages = tv.search('thịt ba rọi giá ' + 'x' * 500, limit=99, domains=['bachhoaxanh.com'])
        (url,), kw = post.call_args
        self.assertEqual(url, 'https://api.tavily.com/search')
        self.assertEqual(kw['headers']['Authorization'], 'Bearer ' + TV['TAVILY_API_KEY'])
        b = kw['json']
        self.assertEqual((len(b['query']), b['max_results'], b['search_depth'], b['include_domains'], b['include_raw_content']), (400, 20, 'basic', ['bachhoaxanh.com'], False))
        self.assertEqual(len(pages), 1)
        self.assertEqual((pages[0].engine, pages[0].score, pages[0].title), ('tavily', 0.91, 'Thịt ba rọi'))
        self.assertEqual(tv.usage.tv_search, 1)                              # mỗi Search basic tính 1 credit
        self.assertEqual(tv.usage.search_calls, 1)

    def test_empty_search_still_costs_a_credit_but_is_not_counted_as_result(self):
        tv = provider.Tavily()
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': []})):
            self.assertEqual(tv.search('abc'), [])
        self.assertEqual((tv.usage.tv_search, tv.usage.search_calls), (1, 0))

    def test_extract_request_response_credits_and_failures(self):
        tv = provider.Tavily()
        ok = Resp(200, {'results': [{'url': 'https://www.cooponline.vn/p', 'raw_content': '# Thịt\n145.000đ', 'images': []}], 'failed_results': []})
        with mock.patch('apps.ai.provider.httpx.post', return_value=ok) as post:
            page = tv.fetch('https://www.cooponline.vn/p')
        self.assertEqual(post.call_args[0][0], 'https://api.tavily.com/extract')
        self.assertEqual(post.call_args[1]['json'], {'urls': ['https://www.cooponline.vn/p'], 'extract_depth': 'basic', 'format': 'markdown'})
        self.assertIn('145.000đ', page.text)
        self.assertAlmostEqual(tv.usage.tv_extract, 0.2)                    # 5 trang lấy được = 1 credit (basic)
        failed = Resp(200, {'results': [], 'failed_results': [{'url': 'https://a.vn', 'error': 'Failed to retrieve content'}]})
        with mock.patch('apps.ai.provider.httpx.post', return_value=failed):
            with self.assertRaisesRegex(provider.PageError, 'Failed to retrieve'):
                tv.fetch('https://a.vn')
        self.assertAlmostEqual(tv.usage.tv_extract, 0.2)                    # URL lỗi không tính tiền
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': [{'url': 'u', 'raw_content': '  '}]})):
            with self.assertRaises(provider.PageError):
                tv.fetch('https://a.vn')

    @override_settings(TAVILY_EXTRACT_DEPTH='advanced')
    def test_advanced_extract_costs_double(self):
        tv = provider.Tavily()
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': [{'url': 'u', 'raw_content': 'x'}]})) as post:
            tv.fetch('https://a.vn')
        self.assertEqual(post.call_args[1]['json']['extract_depth'], 'advanced')
        self.assertAlmostEqual(tv.usage.tv_extract, 0.4)

    def test_errors(self):
        tv = provider.Tavily()
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(401, {'detail': {'error': 'Unauthorized: missing or invalid API key.'}})):
            with self.assertRaises(provider.FatalAIError):
                tv.search('abc')
        for code in (432, 433):
            with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(code, {'detail': {'error': 'limit'}})):
                with self.assertRaisesRegex(provider.FatalAIError, 'hạn mức'):
                    tv.search('abc')
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(422, {'detail': [{'type': 'string_type', 'loc': ['body', 'query'], 'msg': 'Input should be a valid string'}]})) as post:
            with self.assertRaisesRegex(provider.AIError, 'valid string'):
                tv.search('abc')
        self.assertEqual(post.call_count, 1)                                 # 4xx khác không thử lại
        seq = [Resp(429, {'detail': {'error': 'blocked'}}, headers={'Retry-After': '5'}), Resp(200, {'results': [{'url': 'https://a.vn/x', 'title': 't'}]})]
        with mock.patch('apps.ai.provider.httpx.post', side_effect=seq) as post:
            self.assertEqual(len(tv.search('abc')), 1)
        self.assertEqual(post.call_count, 2)
        self.sleep.assert_any_call(5.0)                                      # đợi theo Retry-After

    def test_key_never_sent_to_deepseek_and_vice_versa(self):
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': []})) as post:
            provider.Tavily().search('abc')
            provider.DeepSeek().search('abc')
        auth = [c[1]['headers']['Authorization'] for c in post.call_args_list]
        self.assertEqual(auth, ['Bearer ' + TV['TAVILY_API_KEY'], 'Bearer ' + TV['DEEPSEEK_API_KEY']])


class FakeEngine:
    def __init__(self, name, pages=None, search_exc=None, fetch_exc=None, text='nội dung'):
        self.engine, self.pages, self.search_exc, self.fetch_exc, self.text = name, pages or [], search_exc, fetch_exc, text
        self.search_calls = self.fetch_calls = 0

    def search(self, query, limit=5, need_content=False, ori_question=None, domains=None):
        self.search_calls += 1
        if self.search_exc:
            raise self.search_exc
        return [provider.Page(url=u, engine=self.engine) for u in self.pages]

    def fetch(self, url, max_chars=None):
        self.fetch_calls += 1
        if self.fetch_exc:
            raise self.fetch_exc
        return provider.Page(url=url, text=self.text, engine=self.engine)


def hybrid(*engines):
    return provider.Hybrid(llm=mock.Mock(), engines=list(engines), usage=provider.Usage())


class HybridFallback(SimpleTestCase):
    D = ['bachhoaxanh.com']

    def test_first_engine_that_answers_wins_and_second_is_not_called(self):
        t, d = FakeEngine('tavily', ['https://www.bachhoaxanh.com/a']), FakeEngine('deepseek', ['https://www.bachhoaxanh.com/b'])
        pages = hybrid(t, d).search('q', domains=self.D)
        self.assertEqual([p.url for p in pages], ['https://www.bachhoaxanh.com/a'])
        self.assertEqual((t.search_calls, d.search_calls), (1, 0))

    def test_falls_back_when_first_has_no_page_on_the_domain(self):
        t, d = FakeEngine('tavily', ['https://khac.example.com/x']), FakeEngine('deepseek', ['https://www.bachhoaxanh.com/b'])
        pages = hybrid(t, d).search('q', domains=self.D)
        self.assertEqual([(p.url, p.engine) for p in pages], [('https://www.bachhoaxanh.com/b', 'deepseek')])
        self.assertEqual((t.search_calls, d.search_calls), (1, 1))

    def test_fatal_engine_is_dropped_for_the_rest_of_the_run(self):
        t = FakeEngine('tavily', search_exc=provider.FatalAIError('hết hạn mức'))
        d = FakeEngine('deepseek', ['https://www.bachhoaxanh.com/b'])
        h = hybrid(t, d)
        self.assertTrue(h.search('q', domains=self.D))
        self.assertTrue(h.search('q2', domains=self.D))
        self.assertEqual((t.search_calls, d.search_calls), (1, 2))          # Tavily chỉ bị gọi một lần rồi bị loại
        self.assertEqual(h.dead, {'tavily'})

    def test_all_engines_dead_raises_fatal(self):
        h = hybrid(FakeEngine('tavily', search_exc=provider.FatalAIError('a')), FakeEngine('deepseek', search_exc=provider.FatalAIError('b')))
        with self.assertRaises(provider.FatalAIError):
            h.search('q')
        with self.assertRaises(provider.FatalAIError):
            h.search('q')

    def test_errors_vs_clean_empty(self):
        boom = provider.AIError('mạng lỗi')
        with self.assertRaises(provider.AIError):                             # cả hai đều lỗi: báo lỗi, không nói "không tìm thấy"
            hybrid(FakeEngine('tavily', search_exc=boom), FakeEngine('deepseek', search_exc=boom)).search('q')
        self.assertEqual(hybrid(FakeEngine('tavily', search_exc=boom), FakeEngine('deepseek', [])).search('q', domains=self.D), [])   # một bên trả lời rỗng: không có kết quả

    def test_fetch_prefers_engine_that_found_url_then_falls_back(self):
        t = FakeEngine('tavily', ['https://www.bachhoaxanh.com/a'], fetch_exc=provider.PageError('chặn'))
        d = FakeEngine('deepseek', text='nội dung từ DeepSeek')
        h = hybrid(t, d)
        h.search('q', domains=self.D)
        page = h.fetch('https://www.bachhoaxanh.com/a')
        self.assertEqual((page.engine, page.text, t.fetch_calls, d.fetch_calls), ('deepseek', 'nội dung từ DeepSeek', 1, 1))
        both = hybrid(FakeEngine('tavily', fetch_exc=provider.PageError('x')), FakeEngine('deepseek', fetch_exc=provider.PageError('y')))
        with self.assertRaises(provider.PageError):
            both.fetch('https://a.vn')
        d2 = FakeEngine('deepseek', ['https://www.bachhoaxanh.com/c'], text='ok')
        h2 = hybrid(FakeEngine('tavily'), d2)
        h2.search('q', domains=self.D)
        self.assertEqual(h2.fetch('https://www.bachhoaxanh.com/c').engine, 'deepseek')    # URL do DeepSeek tìm ra thì đọc bằng DeepSeek trước


class EngineOrder(SimpleTestCase):
    def test_order_by_choice_and_keys(self):
        with override_settings(TAVILY_API_KEY=''):
            self.assertEqual([provider.engine_order(c) for c in ('auto', 'tavily', 'deepseek')], [['deepseek'], ['deepseek'], ['deepseek']])
        with override_settings(TAVILY_API_KEY='tvly-x'):
            self.assertEqual([provider.engine_order(c) for c in ('auto', 'tavily', 'deepseek')], [['tavily', 'deepseek'], ['tavily'], ['deepseek']])

    @override_settings(**TV)
    def test_get_provider_builds_hybrid_with_shared_usage(self):
        with mock.patch('apps.ai.provider.engine_order', return_value=['tavily', 'deepseek']):
            h = provider.get_provider()
        self.assertIsInstance(h, provider.Hybrid)
        self.assertEqual([e.engine for e in h.engines], ['tavily', 'deepseek'])
        self.assertTrue(h.engines[0].usage is h.usage and h.llm.usage is h.usage)

    def test_usage_label_and_cost(self):
        u = provider.Usage()
        u.note('tavily', 'search')
        u.note('tavily', 'fetch')
        u.note('deepseek', 'search')
        u.tv_search, u.tv_extract = 1, 0.2
        self.assertEqual(u.engines_label(), 'Tavily 1 tìm/1 trang + DeepSeek 1 tìm/0 trang')
        self.assertAlmostEqual(u.cost(), 1.2 * 0.008, places=6)
