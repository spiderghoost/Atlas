import importlib.util
import os
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load key=value pairs from .env if present (safe no-op if absent)
_env_file = BASE_DIR / '.env'
if _env_file.exists():
    for _line in _env_file.read_text(encoding='utf-8', errors='ignore').splitlines():
        _line = _line.strip()
        if _line and not _line.startswith('#') and '=' in _line:
            _k, _v = _line.split('=', 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

IS_HF_SPACE = bool(os.getenv('SPACE_ID') or os.getenv('HF_SPACE'))
IS_AZURE_PROD = bool(os.getenv('ATLAS_PRODUCTION') or os.getenv('ATLAS_DOMAIN'))
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'atlas-insecure-dev-key-graduation-project-2026')

DEBUG = os.getenv('DEBUG', 'False' if (IS_HF_SPACE or IS_AZURE_PROD) else 'True').lower() in ('true', '1', 'yes')

ALLOWED_HOSTS = ['*']

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Internal ATLAS applications
    'apps.warehouse',
    'apps.realtime',
    'apps.platform_core',
    'apps.api',
    'apps.web',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
]
if importlib.util.find_spec('whitenoise'):
    MIDDLEWARE.append('whitenoise.middleware.WhiteNoiseMiddleware')
MIDDLEWARE += [
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
]
if not IS_HF_SPACE:
    MIDDLEWARE.append('django.middleware.clickjacking.XFrameOptionsMiddleware')

ROOT_URLCONF = 'atlas.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'atlas.wsgi.application'
ASGI_APPLICATION = 'atlas.asgi.application'

# Database Configuration: PostgreSQL 16 + pgvector with seamless SQLite fallback
USE_POSTGRES = os.getenv('USE_POSTGRES', 'False').lower() in ('true', '1', 'yes')

if USE_POSTGRES:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('POSTGRES_DB', 'atlas_db'),
            'USER': os.getenv('POSTGRES_USER', 'postgres'),
            'PASSWORD': os.getenv('POSTGRES_PASSWORD', 'postgres'),
            'HOST': os.getenv('POSTGRES_HOST', 'localhost'),
            'PORT': os.getenv('POSTGRES_PORT', '5432'),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'data' / 'atlas.sqlite3',
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
if importlib.util.find_spec('whitenoise'):
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
    }

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

CSRF_TRUSTED_ORIGINS = [
    'http://127.0.0.1:8000',
    'http://localhost:8000',
    'http://127.0.0.1:8080',
    'http://localhost:8080',
    'http://127.0.0.1:7860',
    'http://localhost:7860',
    'https://*.hf.space',
    'https://huggingface.co',
    'https://*.huggingface.co',
]
if os.getenv('EXTRA_CSRF_ORIGIN'):
    CSRF_TRUSTED_ORIGINS.append(os.getenv('EXTRA_CSRF_ORIGIN'))
if os.getenv('ATLAS_DOMAIN'):
    _dom = os.getenv('ATLAS_DOMAIN').strip().removeprefix('https://').removeprefix('http://').rstrip('/')
    CSRF_TRUSTED_ORIGINS += [f'https://{_dom}', f'https://www.{_dom}', f'http://{_dom}']
if os.getenv('ATLAS_PUBLIC_IP'):
    _ip = os.getenv('ATLAS_PUBLIC_IP').strip()
    CSRF_TRUSTED_ORIGINS += [f'http://{_ip}', f'https://{_ip}']

SESSION_COOKIE_HTTPONLY = True
if IS_HF_SPACE:
    SESSION_COOKIE_SAMESITE = 'None'
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SAMESITE = 'None'
    CSRF_COOKIE_SECURE = True
else:
    SESSION_COOKIE_SAMESITE = 'Lax'

from atlas.milestone_config import get_active_milestone
ATLAS_MILESTONE = get_active_milestone()

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ATLAS Data Warehouse specific paths
DATA_DIR = BASE_DIR / 'data'
RAW_DATA_DIR = DATA_DIR / 'raw'
PROCESSED_DATA_DIR = DATA_DIR / 'processed'

# Google Identity Services (OAuth 2.0 ID Token verification) & Email OTP SMTP
# GSI popup sign-in requires same-origin-allow-popups & strict-origin-when-cross-origin
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin-allow-popups'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '').strip()
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com').strip()
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '').strip()
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '').strip()
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER or 'no-reply@atlas-econ.org').strip()
ATLAS_SUPPORT_EMAIL = os.getenv('ATLAS_SUPPORT_EMAIL', EMAIL_HOST_USER or 'atlassupportmail@gmail.com').strip()
ATLAS_GUEST_SESSION_SECONDS = int(os.getenv('ATLAS_GUEST_SESSION_SECONDS', '60'))
ATLAS_IDLE_TIMEOUT_MINUTES = int(os.getenv('ATLAS_IDLE_TIMEOUT_MINUTES', '60'))
if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Strict production RBAC: demo-login is allowed publicly ONLY in DEBUG/test mode unless explicitly opted in
ATLAS_ALLOW_PUBLIC_DEMO_LOGIN = os.getenv(
    'ATLAS_ALLOW_PUBLIC_DEMO_LOGIN',
    'True' if DEBUG else 'False',
).lower() in ('true', '1', 'yes')

for p in [DATA_DIR, RAW_DATA_DIR, PROCESSED_DATA_DIR]:
    p.mkdir(parents=True, exist_ok=True)
