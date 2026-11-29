"""Cấu hình Django cho Vị và Ví.

Mọi giá trị nhạy cảm (khóa API, SECRET_KEY) đọc từ biến môi trường hoặc file `.env`
(xem `.env.example`). Không ghi khóa thật vào mã nguồn.
"""
import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


DEBUG = env_bool('DJANGO_DEBUG', True)
# Bật nút "Dùng thử" một chạm trên trang đăng nhập (tài khoản demo tạo bằng `manage.py seed_demo`).
DEMO_MODE = env_bool('DEMO_MODE', DEBUG)
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or 'dev-only-khong-dung-cho-production'
if not DEBUG and SECRET_KEY.startswith('dev-only'):
    raise RuntimeError('Đặt DJANGO_SECRET_KEY khi chạy với DJANGO_DEBUG=0.')
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'apps.accounts',
    'apps.catalog',
    'apps.planner',
    'apps.pantry',
    'apps.shopping',
    'apps.kitchens',
    'apps.community',
    'apps.ai',
    'apps.web',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [BASE_DIR / 'templates'],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'apps.web.context.site',
    ]},
}]

WSGI_APPLICATION = 'config.wsgi.application'



def database_from_env():
    """DATABASE_URL=postgres://người-dùng:mật-khẩu@máy:5432/tên-csdl cho máy chủ thật; không đặt thì dùng SQLite (đường dẫn DJANGO_DB_PATH)."""
    url = os.environ.get('DATABASE_URL', '').strip()
    if not url:
        return {'ENGINE': 'django.db.backends.sqlite3', 'NAME': os.environ.get('DJANGO_DB_PATH') or BASE_DIR / 'db.sqlite3',
                # WAL: nhiều tiến trình đọc cùng lúc với một tiến trình ghi (web và việc làm mới giá chạy song song)
                'OPTIONS': {'timeout': 20, 'init_command': 'PRAGMA journal_mode=WAL;'}}
    u = urlparse(url)
    if u.scheme not in ('postgres', 'postgresql'):
        raise RuntimeError('DATABASE_URL chỉ hỗ trợ dạng postgres://người-dùng:mật-khẩu@máy:cổng/tên-csdl.')
    return {'ENGINE': 'django.db.backends.postgresql', 'NAME': unquote(u.path.lstrip('/')), 'USER': unquote(u.username or ''),
            'PASSWORD': unquote(u.password or ''), 'HOST': u.hostname or '', 'PORT': str(u.port or ''), 'CONN_MAX_AGE': 60,
            'OPTIONS': dict(parse_qsl(u.query))}


DATABASES = {'default': database_from_env()}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'planner:home'
LOGOUT_REDIRECT_URL = 'web:landing'

LANGUAGE_CODE = 'vi'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_AUTOREFRESH = DEBUG

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14

# ---------------------------------------------------------------- Chạy thật (DJANGO_DEBUG=0)
# DJANGO_HTTPS: toàn bộ site chạy qua HTTPS (mặc định bật khi DEBUG tắt). Chỉ đặt 0 để thử trên mạng nội bộ, không dùng trên internet.
HTTPS = env_bool('DJANGO_HTTPS', not DEBUG)
# DJANGO_BEHIND_PROXY: đứng sau Caddy/nginx/Cloudflare đã tự xử lý HTTPS, tin tiêu đề X-Forwarded-Proto.
if env_bool('DJANGO_BEHIND_PROXY', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
if HTTPS:
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r'^healthz/$']                  # để Docker và bộ cân bằng tải hỏi sức khỏe qua HTTP thường
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_HSTS_SECONDS', 60 * 60 * 24 * 365))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('DJANGO_HSTS_SUBDOMAINS', False)
SECURE_REFERRER_POLICY = 'same-origin'

# Email (quên mật khẩu): đặt EMAIL_HOST để gửi thật qua SMTP; không đặt thì thư được in ra màn hình chạy máy chủ (chỉ để thử).
if os.environ.get('EMAIL_HOST'):
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = os.environ['EMAIL_HOST']
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
    EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
    EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
    EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', False)
    EMAIL_TIMEOUT = 15
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Vị và Ví <no-reply@localhost>')
PASSWORD_RESET_TIMEOUT = 60 * 60 * 2                         # liên kết đặt lại mật khẩu có hiệu lực 2 giờ

LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'formatters': {'plain': {'format': '%(asctime)s %(levelname)s %(name)s: %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'}},
    'root': {'handlers': ['console'], 'level': os.environ.get('DJANGO_LOG_LEVEL', 'INFO')},
}

# ---------------------------------------------------------------- AI
# provider: 'deepseek' (gọi thật khi có khóa) hoặc 'mock' (dữ liệu mẫu có sẵn, chạy được khi không có mạng).
# Thiếu DEEPSEEK_API_KEY thì tự rơi về 'mock' và giao diện ghi rõ "dữ liệu mẫu".
AI_PROVIDER = os.environ.get('AI_PROVIDER', 'deepseek')
DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY', '')
DEEPSEEK_BASE_URL = os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com')
DEEPSEEK_MODEL = os.environ.get('DEEPSEEK_MODEL', 'deepseek-flash')
# Tavily (tùy chọn): công cụ tìm và đọc trang tốt hơn, giới hạn tên miền chính xác. DeepSeek vẫn là mô hình trích xuất.
TAVILY_API_KEY = os.environ.get('TAVILY_API_KEY', '')
TAVILY_BASE_URL = os.environ.get('TAVILY_BASE_URL', 'https://api.tavily.com')
TAVILY_EXTRACT_DEPTH = os.environ.get('TAVILY_EXTRACT_DEPTH', 'basic')    # basic: 5 trang = 1 credit; advanced: 5 trang = 2 credit, đọc được trang nhiều JavaScript
AI_SYNC_JOBS = env_bool('AI_SYNC_JOBS', False)   # True: chạy việc AI ngay trong yêu cầu (dùng cho test, không dùng khi chạy thật)
DEEPSEEK_SEARCH_PATH = os.environ.get('DEEPSEEK_SEARCH_PATH', '/v1/tools/search')
DEEPSEEK_FETCH_PATH = os.environ.get('DEEPSEEK_FETCH_PATH', '/v1/tools/fetch')
AI_TIMEOUT_SECONDS = float(os.environ.get('AI_TIMEOUT_SECONDS', '45'))
AI_MAX_FETCH_CHARS = int(os.environ.get('AI_MAX_FETCH_CHARS', '12000'))
# Chỉ lấy nội dung từ các tên miền này khi người dùng không tự thêm nguồn riêng.
AI_DEFAULT_SOURCES = ['bachhoaxanh.com', 'cooponline.vn', 'winmart.vn']

# Giá gói, hạn mức, phí giao, ngày dùng thử KHÔNG đặt ở đây: lưu trong cơ sở dữ liệu, nhân viên sửa ở trang
# Quản lý giá → Gói và hạn mức (mặc định xem apps/accounts/tiers.py).
