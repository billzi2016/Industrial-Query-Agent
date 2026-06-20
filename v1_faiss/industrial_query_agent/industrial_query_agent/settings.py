"""v1 FAISS 方案的 Django 配置。"""

import os
import sys
from pathlib import Path

import yaml

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = "django-insecure-v^l_c^@(5b+k!u%^zd6cyy06^oz!6ro=$h)7lfaw2^e+2f1cj7"

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = True

ALLOWED_HOSTS = []


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "query_app",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "industrial_query_agent.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "industrial_query_agent.wsgi.application"


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATA_UPLOAD_MAX_MEMORY_SIZE = 100 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 100 * 1024 * 1024


def _load_project_config() -> dict:
    """读取项目配置；settings 阶段只使用轻量 YAML，不引入业务模块。"""

    config_path = BASE_DIR / "config.yaml"
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


_PROJECT_CONFIG = _load_project_config()
_QUEUE_CONFIG = _PROJECT_CONFIG.get("queue", {})
_QUEUE_MODE = os.environ.get("IQA_QUEUE_MODE", _QUEUE_CONFIG.get("mode", "filesystem")).lower()
_IS_TESTING = "test" in sys.argv

# Celery 测试强制 eager，真实开发默认 filesystem broker，避免上传请求阻塞长 PDF 处理。
CELERY_TASK_ALWAYS_EAGER = _IS_TESTING or _QUEUE_MODE == "eager"
CELERY_TASK_EAGER_PROPAGATES = True

if _QUEUE_MODE == "redis":
    CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", _QUEUE_CONFIG.get("broker_url", "redis://localhost:6379/0"))
    CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", _QUEUE_CONFIG.get("result_backend", "redis://localhost:6379/1"))
else:
    _QUEUE_DIR = BASE_DIR / _QUEUE_CONFIG.get("filesystem_queue_dir", "runtime/celery_queue")
    _QUEUE_INOUT_DIR = _QUEUE_DIR / "inout"
    _QUEUE_PROCESSED_DIR = _QUEUE_DIR / "processed"
    _QUEUE_INOUT_DIR.mkdir(parents=True, exist_ok=True)
    _QUEUE_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    CELERY_BROKER_URL = "filesystem://"
    CELERY_BROKER_TRANSPORT_OPTIONS = {
        "data_folder_in": str(_QUEUE_INOUT_DIR),
        "data_folder_out": str(_QUEUE_INOUT_DIR),
        "data_folder_processed": str(_QUEUE_PROCESSED_DIR),
    }
    CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "cache+memory://")
