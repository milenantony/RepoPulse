import os

from .settings import *

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

GEMINI_API_KEY = ""

# Celery reads this environment variable before its configured broker URL.
os.environ["CELERY_BROKER_URL"] = CELERY_BROKER_URL = "memory://"
