"""Chép khóa DeepSeek và/hoặc Tavily từ file .env của dự án khác sang .env của Vị và Ví, KHÔNG in khóa ra màn hình.

    python tools/copy_ai_keys.py "D:/duong-dan/du-an-khac/.env"              # chép cả hai khóa nếu có
    python tools/copy_ai_keys.py "D:/duong-dan/du-an-khac/.env" --tavily     # chỉ Tavily
    python tools/copy_ai_keys.py "D:/duong-dan/du-an-khac/.env" --deepseek   # chỉ DeepSeek

DeepSeek: đọc DEEPSEEK_API_KEY hoặc LLM_API_KEY (nếu có LLM_API_BASE thì phải trỏ tới api.deepseek.com), ghi thành DEEPSEEK_API_KEY.
Tavily:   đọc TAVILY_API_KEY (dạng tvly-...), ghi thành TAVILY_API_KEY.
Ghi vào .env của dự án này (tạo từ .env.example nếu chưa có). .env đã nằm trong .gitignore.
Lưu ý: dùng khóa của dự án nào thì chi phí và hạn mức tính vào tài khoản của dự án đó.
"""
import os
import re
import sys
from urllib.parse import urlparse

args = [a for a in sys.argv[1:] if not a.startswith('--')]
flags = {a for a in sys.argv[1:] if a.startswith('--')}
if len(args) != 1 or not flags <= {'--tavily', '--deepseek'}:
    sys.exit(__doc__)
want = {'deepseek', 'tavily'} if not flags else {f[2:] for f in flags}
src = args[0]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

vals = {}
for ln in open(src, encoding='utf-8', errors='replace').read().splitlines():
    m = re.match(r'\s*(?:export\s+)?(LLM_API_KEY|DEEPSEEK_API_KEY|LLM_API_BASE|DEEPSEEK_BASE_URL|TAVILY_API_KEY)\s*=\s*(.*)$', ln)
    if m:
        vals[m.group(1)] = m.group(2).strip().strip('"\'')

found = {}
if 'deepseek' in want:
    key = vals.get('DEEPSEEK_API_KEY') or vals.get('LLM_API_KEY') or ''
    base = vals.get('DEEPSEEK_BASE_URL') or vals.get('LLM_API_BASE') or ''
    if key and base and (urlparse(base).hostname or '') != 'api.deepseek.com':
        print('Bỏ qua DeepSeek: file nguồn trỏ tới máy chủ khác api.deepseek.com.')
    elif key.startswith('sk-') and len(key) >= 20:
        found['DEEPSEEK_API_KEY'] = key
    else:
        print('Không thấy khóa DeepSeek (dạng sk-...) trong file nguồn.')
if 'tavily' in want:
    key = vals.get('TAVILY_API_KEY', '')
    if key.startswith('tvly-') and len(key) >= 20:
        found['TAVILY_API_KEY'] = key
    else:
        print('Không thấy khóa Tavily (dạng tvly-...) trong file nguồn.')
if not found:
    sys.exit('Dừng lại: không có khóa nào để chép.')

dst = os.path.join(root, '.env')
if os.path.exists(dst):
    lines = open(dst, encoding='utf-8').read().splitlines()
else:
    ex = os.path.join(root, '.env.example')
    lines = open(ex, encoding='utf-8').read().splitlines() if os.path.exists(ex) else []
for name, key in found.items():
    for i, ln in enumerate(lines):
        if re.match(rf'\s*{name}\s*=', ln):
            lines[i] = f'{name}={key}'
            break
    else:
        lines.append(f'{name}={key}')
with open(dst, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(lines).rstrip('\n') + '\n')
print('Đã ghi vào', dst + ':', ', '.join(f'{n} ({len(k)} ký tự)' for n, k in found.items()), '. Chạy: python manage.py ai_check')
