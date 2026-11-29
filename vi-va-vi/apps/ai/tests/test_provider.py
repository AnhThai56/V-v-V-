"""Kiểm thử bộ kết nối DeepSeek theo đúng hợp đồng HTTP trong tài liệu (không gọi mạng thật: httpx.post được giả lập)."""
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.ai import provider


class Resp:
    def __init__(self, code=200, data=None):
        self.status_code, self._data = code, data if data is not None else {}

    def json(self):
        return self._data


def err(code, msg='x'):
    return Resp(code, {'error': {'message': msg, 'type': 'invalid_request_error', 'param': None, 'code': 'invalid_request_error'}})


KEY = 'sk-test-khong-phai-khoa-that'


@override_settings(DEEPSEEK_API_KEY=KEY, AI_PROVIDER='deepseek', DEEPSEEK_BASE_URL='https://api.deepseek.com', DEEPSEEK_MODEL='deepseek-flash')
class DeepSeekContract(SimpleTestCase):
    def setUp(self):
        self.sleep = mock.patch('apps.ai.provider.time.sleep').start()
        self.addCleanup(mock.patch.stopall)

    def test_search_request_and_response(self):
        rows = [{'rerank_score': 2.4, 'title': 'Thịt ba rọi', 'url': 'https://www.bachhoaxanh.com/thit', 'snippet': 'sn', 'summary': 'sm', 'content': '',
                 'site_name': 'BHX', 'site_icon': None, 'date': None, 'authority': 3}, {'title': 'bad', 'url': 'ftp://x'}]
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': rows})) as post:
            pages = provider.DeepSeek().search('x' * 200 + ' site:bachhoaxanh.com', limit=99, ori_question='Giá thịt ba rọi bao nhiêu')
        (url,), kw = post.call_args
        self.assertEqual(url, 'https://api.deepseek.com/v1/tools/search')
        self.assertEqual(kw['headers']['Authorization'], f'Bearer {KEY}')
        body = kw['json']
        self.assertEqual((len(body['query']), body['count'], body['need_content'], body['ori_question']), (128, 50, False, 'Giá thịt ba rọi bao nhiêu'))
        self.assertEqual(len(pages), 1)                                     # dòng có url không phải http bị bỏ
        self.assertEqual((pages[0].title, pages[0].score, pages[0].authority, pages[0].summary), ('Thịt ba rọi', 2.4, 3, 'sm'))

    def test_empty_search_is_not_billed_and_non_empty_is(self):
        ds = provider.DeepSeek()
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': []})):
            self.assertEqual(ds.search('abc'), [])
        self.assertEqual(ds.usage.search_calls, 0)
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'results': [{'url': 'https://a.vn/x', 'title': 't'}]})):
            ds.search('abc')
        self.assertEqual(ds.usage.search_calls, 1)

    def test_fetch_request_response_and_page_errors(self):
        ds = provider.DeepSeek()
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'title': 'T', 'content': '# T\n145.000đ'})) as post:
            page = ds.fetch('https://www.cooponline.vn/p')
        self.assertEqual(post.call_args[0][0], 'https://api.deepseek.com/v1/tools/fetch')
        self.assertEqual(post.call_args[1]['json'], {'url': 'https://www.cooponline.vn/p'})
        self.assertIn('145.000đ', page.text)
        self.assertEqual(ds.usage.fetch_calls, 1)
        for code in (403, 404):
            with mock.patch('apps.ai.provider.httpx.post', return_value=err(code)) as post:
                with self.assertRaises(provider.PageError):
                    ds.fetch('https://a.vn/x')
            self.assertEqual(post.call_count, 1)                           # không thử lại lỗi 4xx
        with mock.patch('apps.ai.provider.httpx.post', return_value=Resp(200, {'title': 'T', 'content': '  '})):
            with self.assertRaises(provider.PageError):
                ds.fetch('https://a.vn/x')
        self.assertEqual(ds.usage.fetch_calls, 1)                          # trang rỗng không bị tính
        with self.assertRaises(provider.PageError):
            ds.fetch('https://a.vn/' + 'x' * 9000)

    def test_error_mapping_and_retry_rules(self):
        ds = provider.DeepSeek()
        with mock.patch('apps.ai.provider.httpx.post', return_value=err(401)):
            with self.assertRaises(provider.FatalAIError):
                ds.search('abc')
        with mock.patch('apps.ai.provider.httpx.post', return_value=err(402)):
            with self.assertRaisesRegex(provider.FatalAIError, 'hết số dư'):
                ds.search('abc')
        with mock.patch('apps.ai.provider.httpx.post', return_value=err(400, "'count' must be between 1 and 50")) as post:
            with self.assertRaises(provider.AIError) as cm:
                ds.search('abc')
        self.assertNotIsInstance(cm.exception, provider.FatalAIError)
        self.assertEqual(post.call_count, 1)                               # 400 không thử lại
        seq = [err(429), Resp(200, {'results': [{'url': 'https://a.vn/x', 'title': 't'}]})]
        with mock.patch('apps.ai.provider.httpx.post', side_effect=seq) as post:
            self.assertEqual(len(ds.search('abc')), 1)
        self.assertEqual(post.call_count, 2)                               # 429 chờ rồi thử lại, thành công
        self.assertTrue(self.sleep.called)
        with mock.patch('apps.ai.provider.httpx.post', return_value=err(503)) as post:
            with self.assertRaises(provider.AIError):
                ds.search('abc')
        self.assertEqual(post.call_count, 3)                               # 5xx thử tối đa 3 lần rồi bỏ

    def test_chat_disables_thinking_and_json_mode_retries_blank(self):
        ds = provider.DeepSeek()
        good = Resp(200, {'choices': [{'message': {'content': '{"found": true}'}}], 'usage': {'prompt_tokens': 100, 'completion_tokens': 10}})
        blank = Resp(200, {'choices': [{'message': {'content': '   '}}], 'usage': {'prompt_tokens': 50, 'completion_tokens': 1}})
        with mock.patch('apps.ai.provider.httpx.post', side_effect=[blank, good]) as post:
            data = ds.chat_json([{'role': 'system', 'content': 'Chỉ trả lời'}, {'role': 'user', 'content': 'hỏi'}], max_tokens=300)
        self.assertEqual(data, {'found': True})
        self.assertEqual(post.call_count, 2)                               # nội dung rỗng ở chế độ JSON: thử lại một lần
        body = post.call_args[1]['json']
        self.assertEqual((body['model'], body['thinking'], body['response_format'], body['max_tokens']), ('deepseek-flash', {'type': 'disabled'}, {'type': 'json_object'}, 300))
        self.assertIn('json', body['messages'][-1]['content'].lower())     # DeepSeek yêu cầu có chữ "json" trong prompt
        self.assertEqual((ds.usage.tokens_in, ds.usage.tokens_out), (150, 11))
        with mock.patch('apps.ai.provider.httpx.post', side_effect=[blank, blank]):
            with self.assertRaises(provider.AIError):
                ds.chat_json([{'role': 'user', 'content': 'json'}])

    def test_cost_estimate(self):
        u = provider.Usage(tokens_in=1_000_000, tokens_out=0, ds_search=1000, ds_fetch=1000)
        self.assertAlmostEqual(u.cost(), 0.75 + 0.75 + 0.3, places=6)
        t = provider.Usage(tv_search=100, tv_extract=50)                    # 150 credit Tavily, 0,008 USD mỗi credit
        self.assertAlmostEqual(t.cost(), 150 * 0.008, places=6)
        self.assertGreater(provider.COST_PER_PRICE_ITEM, 0)

    def test_parse_json_variants(self):
        self.assertEqual(provider.parse_json('```json\n{"a": 1}\n```'), {'a': 1})
        self.assertEqual(provider.parse_json('Kết quả: {"a": 2} xong'), {'a': 2})
        with self.assertRaises(provider.AIError):
            provider.parse_json('không phải json')


class KeyIsNeverRequiredForMock(SimpleTestCase):
    @override_settings(DEEPSEEK_API_KEY='', AI_PROVIDER='deepseek')
    def test_no_key_means_mock(self):
        self.assertFalse(provider.is_live())
        self.assertIsInstance(provider.get_provider(), provider.MockProvider)
