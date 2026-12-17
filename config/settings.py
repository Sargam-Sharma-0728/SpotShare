from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
from dotenv import load_dotenv
load_dotenv(BASE_DIR / '.env')
DEBUG = os.getenv('DEBUG', '0').lower() in {'1', 'true', 'yes'}
DEMO_MODE = os.getenv('DEMO_MODE', '1' if DEBUG else '0').lower() in {'1', 'true', 'yes'}
SECRET_KEY = os.getenv('SECRET_KEY') or (os.getenv('DJANGO_SECRET_KEY', 'spotshare-development-only-change-before-deploy') if DEBUG else '')
if not DEBUG and not os.getenv('SECRET_KEY'):
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured('SECRET_KEY must be set when DEBUG is False.')
allowed_hosts_value = os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1' if DEBUG else '')
ALLOWED_HOSTS = [h.strip() for h in allowed_hosts_value.split(',') if h.strip()]
if not DEBUG and not ALLOWED_HOSTS:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured('ALLOWED_HOSTS must list production hostnames when DEBUG is False.')
if DEBUG:
    ALLOWED_HOSTS.extend(h for h in ('localhost', '127.0.0.1') if h not in ALLOWED_HOSTS)
RENDER_EXTERNAL_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME', '').strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv('CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()]
if DEBUG:
    CSRF_TRUSTED_ORIGINS.extend(o for o in ('http://localhost:5500', 'http://127.0.0.1:5500') if o not in CSRF_TRUSTED_ORIGINS)
if RENDER_EXTERNAL_HOSTNAME:
    render_origin = f'https://{RENDER_EXTERNAL_HOSTNAME}'
    if render_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(render_origin)
RAZORPAY_KEY_ID = os.getenv('RAZORPAY_KEY_ID', '').strip()
RAZORPAY_KEY_SECRET = os.getenv('RAZORPAY_KEY_SECRET', '').strip()
RAZORPAY_CREDENTIALS_PRESENT = bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)
RAZORPAY_ENABLED = RAZORPAY_CREDENTIALS_PRESENT and RAZORPAY_KEY_ID.startswith('rzp_test_')
if RAZORPAY_CREDENTIALS_PRESENT and not RAZORPAY_ENABLED:
    import warnings
    warnings.warn('Razorpay is disabled unless RAZORPAY_KEY_ID is a Test Mode key (rzp_test_...).', RuntimeWarning)
from config.database import choose_database
DATABASES = {'default': choose_database()}

INSTALLED_APPS = [
    'django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes',
    'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles', 'django.contrib.postgres',
    'rest_framework', 'django_filters', 'drf_spectacular', 'axes', 'csp',
    'accounts.apps.AccountsConfig', 'listings.apps.ListingsConfig', 'pricing.apps.PricingConfig',
    'bookings.apps.BookingsConfig', 'apikeys.apps.ApikeysConfig', 'payments.apps.PaymentsConfig', 'core.apps.CoreConfig',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware', 'csp.middleware.CSPMiddleware', 'core.middleware.BrowserPolicyMiddleware', 'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware', 'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware',
    'axes.middleware.AxesMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware', 'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'DIRS': [BASE_DIR / 'templates'], 'APP_DIRS': True,
 'OPTIONS': {'context_processors': ['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages','core.context_processors.navigation']}}]
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'
AUTHENTICATION_BACKENDS = ['axes.backends.AxesStandaloneBackend', 'accounts.backends.EmailOrUsernameBackend']
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend' if DEBUG else 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'true').lower() in {'1','true','yes'}
AUTH_PASSWORD_VALIDATORS = [
 {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
 {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
 {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
 {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
PASSWORD_HASHERS = ['django.contrib.auth.hashers.Argon2PasswordHasher','django.contrib.auth.hashers.PBKDF2PasswordHasher']
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage' if not DEBUG else 'django.contrib.staticfiles.storage.StaticFilesStorage'}, 'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'}}
WHITENOISE_MANIFEST_STRICT = False
# In development, WhiteNoise resolves assets from source finders and rechecks
# them on each request. Production serves immutable manifest-hashed assets.
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_AUTOREFRESH = DEBUG
WHITENOISE_MAX_AGE = 0 if DEBUG else 60 * 60 * 24 * 365
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
PERMISSIONS_POLICY = 'camera=(), microphone=(), geolocation=()'
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
ADMIN_URL = os.getenv('ADMIN_URL', 'admin/' if DEBUG else '').strip().strip('/') + '/'
if not DEBUG and (not ADMIN_URL.strip('/') or ADMIN_URL == 'admin/'):
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured('Set ADMIN_URL to a non-default admin path in production.')
CSP_ENFORCE = os.getenv('CSP_ENFORCE', 'false').lower() in {'1','true','yes'}
CSP_DIRECTIVES = {'default-src': ["'self'"], 'script-src': ["'self'", "'unsafe-inline'", 'https://checkout.razorpay.com'], 'style-src': ["'self'", "'unsafe-inline'"], 'img-src': ["'self'", 'data:', 'https://images.unsplash.com'], 'font-src': ["'self'", 'data:'], 'connect-src': ["'self'", 'https://api.razorpay.com'], 'frame-src': ['https://api.razorpay.com', 'https://checkout.razorpay.com'], 'form-action': ["'self'"], 'object-src': ["'none'"], 'base-uri': ["'self'"], 'frame-ancestors': ["'none'"]}
CONTENT_SECURITY_POLICY = {'DIRECTIVES': CSP_DIRECTIVES} if CSP_ENFORCE else None
CONTENT_SECURITY_POLICY_REPORT_ONLY = {'DIRECTIVES': CSP_DIRECTIVES} if not CSP_ENFORCE else None
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
PRICE_REFRESH_MINUTES = int(os.getenv('PRICE_REFRESH_MINUTES', '15'))
REST_FRAMEWORK = {
 'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
 'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.AllowAny'],
 'DEFAULT_FILTER_BACKENDS': ['django_filters.rest_framework.DjangoFilterBackend','rest_framework.filters.OrderingFilter'],
 'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination', 'PAGE_SIZE': 12,
 'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
 'DEFAULT_THROTTLE_CLASSES': ['rest_framework.throttling.AnonRateThrottle','rest_framework.throttling.UserRateThrottle','rest_framework.throttling.ScopedRateThrottle'],
 'DEFAULT_THROTTLE_RATES': {'anon':'60/min','user':'120/min','sensitive':'10/min'},
 'PAGE_SIZE': 12,
}
REST_FRAMEWORK['DEFAULT_PAGINATION_CLASS'] = 'core.pagination.CappedPageNumberPagination'
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 0.25
AXES_LOCKOUT_PARAMETERS = [['username', 'ip_address']]
AXES_USERNAME_CALLABLE = 'accounts.backends.axes_username'
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = 'errors/locked-out.html'
SPECTACULAR_SETTINGS = {'TITLE': 'SpotShare API', 'DESCRIPTION': 'Marketplace for flexible local spaces and equipment.', 'VERSION': '1.0.0'}
