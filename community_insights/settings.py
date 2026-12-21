"""Settings, configured with environment variables.

Settings, configured with environment variables (django-environ); see
docs/reference/configuration.rst for all of them.
"""

# The type hints of django-environ allow no defaults (default: NoValue) and return a union of
# all types; the values are checked by Django and the system checks instead.
# pyright: reportArgumentType=false, reportReturnType=false

import sys
from pathlib import Path

import environ

from community_insights import mail_encryption
from community_insights.cache_url import FILE_CACHE_ENTRIES, default_cache_url

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env()
DATA_DIR = Path(env("DATA_DIR", default=str(BASE_DIR / "data")))
TESTING = "pytest" in sys.modules


def kept_secret(name: str) -> str:
    """A secret from the environment, or generated once into the data directory.

    A secret from the environment, or generated once into the data directory, the same for `make
    run` and the container.

    Args:
        name: The name of the setting and of its file, such as ``SECRET_KEY``.

    Returns:
        The secret.
    """
    if env(name, default=""):
        return env(name)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / name.lower()
    if not path.exists():
        from django.core.management.utils import get_random_secret_key

        path.write_text(get_random_secret_key())
        path.chmod(0o600)
    return path.read_text().strip()


DEBUG = env.bool("DEBUG", default=False)
# A site others can reach: default passwords stop it from starting
# (manage.py check_production). Local tests set PRODUCTION=false. Not DEBUG.
PRODUCTION = env.bool("PRODUCTION", default=True)
SECRET_KEY = kept_secret("SECRET_KEY")
# the stored GitHub tokens are encrypted with it (django-fernet-encrypted-fields)
SALT_KEY = kept_secret("SALT_KEY")

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["*"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# proxies in front of Django that add to X-Forwarded-For: 1 for the nginx of the container

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    # before allauth: its templates in templates/allauth/ replace those of allauth
    "community_insights",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.github",
    "cachalot",
    "django_bootstrap5",
    "django_htmx",
    "django_filters",
    "django_tables2",
    "health_check",
    "ordered_model",
    # the protection against bots (BOTS below); first its page of the challenge of django-waf
    "django_slow_bot_visitors",
    "django_waf",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",  # the language of the browser or chosen
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    # bots (django-slow-bot-visitors, BOTS below): django-waf, with a challenge in JavaScript for
    # pages, never for badges, charts and downloads; crawlers that ignore robots.txt; visitors
    # who read too much. After the sign in: people who are signed in pass. Before the views.
    "django_slow_bot_visitors.waf_middleware.WafMiddleware",
    "django_slow_bot_visitors.crawler_guard.CrawlerGuard",
    "django_slow_bot_visitors.visitor_guard.VisitorGuard",
    "django_htmx.middleware.HtmxMiddleware",  # request.htmx: a request of htmx
    "community_insights.middleware.SafeTimezoneMiddleware",  # django-tz-detect
]
DEBUG_TOOLBAR = DEBUG and not TESTING
if DEBUG_TOOLBAR:
    try:
        import debug_toolbar  # noqa: F401
    except ImportError:
        DEBUG_TOOLBAR = False
if DEBUG_TOOLBAR:
    INSTALLED_APPS.append("debug_toolbar")
    MIDDLEWARE.insert(0, "debug_toolbar.middleware.DebugToolbarMiddleware")
    INTERNAL_IPS = ["127.0.0.1"]

ROOT_URLCONF = "community_insights.urls"
WSGI_APPLICATION = "community_insights.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "community_insights.context.site",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{DATA_DIR / 'db.sqlite3'}")}
DATABASES["default"]["CONN_MAX_AGE"] = 60
if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    # The web server and the worker write at the same time: wait for each other.
    DATABASES["default"].setdefault("OPTIONS", {}).update(
        {
            "timeout": 30,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        }
    )
    # A file, not memory: the browser tests share it between server threads.
    DATABASES["default"]["TEST"] = {"NAME": str(DATA_DIR / "test-db.sqlite3")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# The statistics read the same data again and again: django-cachalot keeps the
# answers of the database until the tables change. The cache is shared by all
# processes (gunicorn workers and the fetch worker), so it is never stale.
# Redis keeps the counts of all processes and django-waf's state. Without REDIS_URL, django-waf is
# off (it needs Redis) and the limits count in the memory of the web process.
REDIS_URL = env("REDIS_URL", default="")
CACHES = {
    "default": env.cache("CACHE_URL", default=default_cache_url(TESTING, REDIS_URL, DATA_DIR))
}
if CACHES["default"]["BACKEND"].endswith("RedisCache"):
    # a Redis that is gone leaves the site without its cache, after a short wait
    CACHES["default"].setdefault("OPTIONS", {}).update(
        {"SOCKET_CONNECT_TIMEOUT": 1, "SOCKET_TIMEOUT": 1, "IGNORE_EXCEPTIONS": True}
    )
if CACHES["default"]["BACKEND"].endswith("FileBasedCache"):
    # a full file cache deletes a third of its entries, by chance, also the notes of cachalot
    # when a table was written: the stamp of the data changes and nothing stays kept
    CACHES["default"].setdefault("OPTIONS", {}).setdefault("MAX_ENTRIES", FILE_CACHE_ENTRIES)
CACHALOT_ENABLED = env.bool("CACHALOT_ENABLED", default=True)

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
SITE_ID = 1
# the name of the site (django.contrib.sites), such as in the subjects of mails; set at each
# start by manage.py prepare (name_site); empty keeps the name it has
SITE_NAME = env("SITE_NAME", default="")
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"

# Sign up with an email address and a password, or with GitHub. GitHub can be
# linked later (/accounts/3rdparty/) or a personal access token can be added.
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = env("ACCOUNT_EMAIL_VERIFICATION", default="optional")
ACCOUNT_UNIQUE_EMAIL = True
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True
SOCIALACCOUNT_STORE_TOKENS = True  # the token is used to query GitHub
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True  # GitHub sign in with a known, verified email
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True

EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_HOST
    else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_SSL, EMAIL_USE_TLS = mail_encryption.encryption(
    EMAIL_PORT,
    env.bool("EMAIL_USE_SSL", default=None),
    env.bool("EMAIL_USE_TLS", default=None),
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="webmaster@localhost")
SOCIALACCOUNT_PROVIDERS = {
    "github": {
        # private repositories: asked only when somebody wants them (GitHub access)
        "SCOPE": env.list("GITHUB_SCOPE", default=["read:user"]),
        **(
            {
                "APP": {
                    "client_id": env("GITHUB_CLIENT_ID"),
                    "secret": env("GITHUB_SECRET", default=""),
                }
            }
            if env("GITHUB_CLIENT_ID", default="")
            else {}
        ),
    }
}

GITHUB_API = env("GITHUB_API", default="https://api.github.com")
# For now only public repositories: private ones are refused (errors/github.py).
PRIVATE_REPOSITORIES = env.bool("PRIVATE_REPOSITORIES", default=False)
# where the code and the documentation of the version that runs are
SOURCE_URL = env("SOURCE_URL", default="https://github.com/PyCalendar/community-insights")
DOCS_URL = env("DOCS_URL", default="https://community-insights.readthedocs.io/en/latest/")
# internal, external-http-container, external-separate-container, inline
# (community_insights/pipeline/modes.py)
FETCH_WORKER = env("FETCH_WORKER", default="internal")
# BOTS: the protection against bots (django-slow-bot-visitors, on django-waf). Visitors without
# an account: repositories added and fetches started per address and hour
# (community_insights/visitor_limit.py), pages per minute and hour and downloads per hour; 0: no
# limit. People who are signed in and addresses of private networks (proxies) are not counted.
VISITOR_SUBMITS_PER_HOUR = env.int("VISITOR_SUBMITS_PER_HOUR", default=10)
VISITOR_FETCHES_PER_HOUR = env.int("VISITOR_FETCHES_PER_HOUR", default=5)
VISITOR_PAGES_PER_MINUTE = env.int("VISITOR_PAGES_PER_MINUTE", default=60)
VISITOR_PAGES_PER_HOUR = env.int("VISITOR_PAGES_PER_HOUR", default=600)
VISITOR_DOWNLOADS_PER_HOUR = env.int("VISITOR_DOWNLOADS_PER_HOUR", default=10)
CACHES["bots"] = (
    {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        # a Redis that is gone lets the visitors through, after a short wait
        "OPTIONS": {"SOCKET_CONNECT_TIMEOUT": 1, "SOCKET_TIMEOUT": 1, "IGNORE_EXCEPTIONS": True},
    }
    if REDIS_URL
    else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "bots"}
)
DJANGO_WAF_ENABLED = bool(REDIS_URL) and env.bool("DJANGO_WAF_ENABLED", default=True)
DJANGO_WAF_REDIS_ALIAS = "bots"
DJANGO_WAF_SIGNING_KEY = kept_secret("DJANGO_WAF_SIGNING_KEY")
# the nginx of the container and the proxies in private networks in front of it, such as Caddy:
# their X-Forwarded-For names the visitor
DJANGO_WAF_TRUSTED_PROXIES = ["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
DJANGO_WAF_FEED_ENABLED = False  # no lists of addresses from other sites, nothing sent to them
DJANGO_WAF_FEED_REPORT = False
DJANGO_WAF_API_ENABLED = False
# the days that the log of refused requests keeps the addresses
DJANGO_WAF_LOG_RETENTION_DAYS = env.int("DJANGO_WAF_LOG_RETENTION_DAYS", default=7)
# requests per address of everything, also charts and badges: a page of statistics loads a dozen
# charts at once, so more than django-waf's 10 a second; the limits of pages count the reading
DJANGO_WAF_RATE_LIMIT_BURST = env.int("DJANGO_WAF_RATE_LIMIT_BURST", default=50)
DJANGO_WAF_RATE_LIMIT_PER_MINUTE = env.int("DJANGO_WAF_RATE_LIMIT_PER_MINUTE", default=600)
DJANGO_WAF_RATE_LIMIT_PER_5MIN = env.int("DJANGO_WAF_RATE_LIMIT_PER_5MIN", default=2000)
# the health check of the container and the files of the site
DJANGO_WAF_EXEMPT_PATHS = ["/health/", "/static/", "/favicon.ico", "/robots.txt"]
DJANGO_WAF_BLOCK_RESPONSE_HANDLER = "django_slow_bot_visitors.waf_handlers.blocked"
DJANGO_WAF_THROTTLE_RESPONSE_HANDLER = "django_slow_bot_visitors.waf_handlers.throttled"
# what django-waf blocks and challenges, in the log of the container
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django_waf": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
# heavy load: so many answers of LOAD_SLOW_SECONDS or longer in a minute, and every visitor who
# is not signed in solves the puzzle first, for LOAD_HOLD_SECONDS (0: never)
LOAD_SLOW_SECONDS = env.float("LOAD_SLOW_SECONDS", default=5)
LOAD_SLOW_PER_MINUTE = env.int("LOAD_SLOW_PER_MINUTE", default=10)
LOAD_HOLD_SECONDS = env.int("LOAD_HOLD_SECONDS", default=600)
SLOW_BOT_VISITORS = {
    "CACHE": "bots",
    "LOAD_SLOW_SECONDS": LOAD_SLOW_SECONDS,
    "LOAD_SLOW_PER_MINUTE": LOAD_SLOW_PER_MINUTE if REDIS_URL else 0,  # the puzzle needs Redis
    "LOAD_HOLD_SECONDS": LOAD_HOLD_SECONDS,
    # no rule counts these: files, badges and charts, which pages and READMEs embed, the polls of
    # progress, and signing in, so that a visitor over a limit can sign in
    "EXEMPT_PATHS": [
        r"^/static/",
        r"^/favicon\.ico$",
        r"^/robots\.txt$",
        r"^/health/",
        r"^/badge/",
        r"^/s/[^/]+/chart/",
        r"^/s/[^/]+/progress\.json$",
        r"^/documents/\d+/progress\.json$",
        r"^/jsi18n/",
        r"^/i18n/",
        r"^/tz_detect/",
        r"^/accounts/",
        r"^/admin/",
        r"^/waf/",  # the challenge of django-waf
    ],
    # programs read these and cannot solve a challenge in JavaScript: the rules limit them
    "CHALLENGE_EXEMPT_PATHS": [
        r"\.json$",
        r"\.txt$",
        r"\.(svg|png)$",  # badges and charts, in READMEs through GitHub's proxy of images
        r"^/badge/",
        r"^/s/[^/]+/chart/",
        r"^/s/[^/]+/data/",  # downloads: CSV, JSON, Parquet, ODS
        r"^/s/[^/]+/contributors\.[a-z]+$",
        r"^/documents/\d+/download/$",
        r"^/health/",
    ],
    "RULES": [
        rule
        for rule, times in (
            (
                {"name": "pages-minute", "rate": f"{VISITOR_PAGES_PER_MINUTE}/m"},
                VISITOR_PAGES_PER_MINUTE,
            ),
            ({"name": "pages-hour", "rate": f"{VISITOR_PAGES_PER_HOUR}/h"}, VISITOR_PAGES_PER_HOUR),
            (
                {
                    "name": "downloads",
                    "rate": f"{VISITOR_DOWNLOADS_PER_HOUR}/h",
                    "paths": [r"^/s/[^/]+/(data/[^/]+|contributors\.[a-z]+)$"],
                },
                VISITOR_DOWNLOADS_PER_HOUR,
            ),
        )
        if times > 0
    ],
    # crawlers may read only what robots.txt allows; link previews of chats read every page
    "ROBOTS": str(BASE_DIR / "static" / "robots.txt"),
    "SIGN_IN_URL": "/accounts/login/",
    # the errors of the site, each with its documentation (community_insights/refusal.py)
    "RESPOND": "community_insights.refusal.respond",
}
if env("CRAWLER_AGENTS", default=None) is not None:
    SLOW_BOT_VISITORS["CRAWLER_AGENTS"] = env("CRAWLER_AGENTS")
# Agents that robots.txt does not stop: the link previews of chats, and programs such as curl
# and Python's HTTP libraries, which download the tables (/s/<scope>/data/); the limits of pages
# and downloads count them. django-waf counts these libraries as crawlers.
SLOW_BOT_VISITORS["LINK_PREVIEW_AGENTS"] = env(
    "LINK_PREVIEW_AGENTS",
    default=r"facebookexternalhit|twitterbot|slackbot|discordbot|linkedinbot|telegrambot"
    r"|whatsapp|mastodon|bluesky|redditbot|iframely|embedly|matrix|skypeuripreview"
    r"|^curl/|^Wget/|python-requests|python-httpx|^httpx/|aiohttp|Go-http-client|Python-urllib",
)
# pull requests and issues the projects of a user may hold, except administrators; 0: no limit
USER_MAX_ITEMS = env.int("USER_MAX_ITEMS", default=100_000)
FETCH_CONCURRENCY = env.int("FETCH_CONCURRENCY", default=4)  # jobs at the same time
GITHUB_MAX_CONCURRENT = env.int("GITHUB_MAX_CONCURRENT", default=20)  # requests
# the replies page queues a fetch for a signed-in person, never waiting for it, of the
# repositories not fetched for so many minutes; for visitors and badges after so many hours
# (0: never), one fetch for the requests that come at the same time
AUTO_FETCH_STALE_HOURS = env.float("AUTO_FETCH_STALE_HOURS", default=24)
AUTO_FETCH_AFTER_MINUTES = env.float("AUTO_FETCH_AFTER_MINUTES", default=15)

# OpenStreetMap's search finds the places of locations that GeoNames does not know; the fetch
# worker asks it at most once a second and at most NOMINATIM_PER_FETCH times a fetch; "" never
NOMINATIM_URL = env("NOMINATIM_URL", default="https://nominatim.openstreetmap.org")
NOMINATIM_PER_FETCH = env.int("NOMINATIM_PER_FETCH", default=100)

CACHE_KEEP_DAYS = env.int("CACHE_KEEP_DAYS", default=90)  # unused data is deleted after
DATABASE_MAX_MB = env.float("DATABASE_MAX_MB", default=1024)  # 1 GB; 0: no limit
DATABASE_MIN_AGE_HOURS = env.float("DATABASE_MIN_AGE_HOURS", default=24)  # never deleted for space
DJANGO_TABLES2_TEMPLATE = "community/table.html"  # Bootstrap 5 with the pager of the site
TZ_DETECT_COUNTRIES = ()  # the time zone of the browser is enough

LANGUAGE_CODE = "en"
# The languages of the pages; the browser chooses, or the switch in the footer.
LANGUAGES = [("en", "English"), ("de", "Deutsch"), ("es", "Español")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
FORMS_URLFIELD_ASSUME_HTTPS = True  # the default of Django 6

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        # names with a hash of the content (style.4f3a1c2b9d0e.css): a new version is a new
        # address, so browsers never keep an old one; nginx lets them keep each for a year
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
