import os

from .base import *  # noqa: F401, F403

DEBUG = True

# Override with a safe dev key if not set
if not SECRET_KEY or SECRET_KEY == "dev-insecure-fallback-key-change-in-prod":  # noqa: F405
    SECRET_KEY = "dev-local-only-secret-key-do-not-use-in-production"

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Flag used by services to skip real WebSocket/external calls during tests
TESTING = True
