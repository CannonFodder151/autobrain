"""Shared test environment.

Config fields that used to default to insecure credentials are now required
(fail closed). Provide non-secret placeholders here so the suite runs without a
real .env; individual test modules may override DATABASE_URL/SECRET_KEY.

DATABASE_URL is normalized to an asyncpg URL before any app module is imported so
CI's postgres service (localhost:5432) is honoured while a psycopg2-style
DATABASE_URL exported by the surrounding host is converted to asyncpg.
"""

import os
from urllib.parse import urlparse, urlunparse

# Force DATABASE_URL to use asyncpg driver (convert postgres:// or postgresql:// to postgresql+asyncpg://)
if "DATABASE_URL" in os.environ:
    parsed = urlparse(os.environ["DATABASE_URL"])
    if parsed.scheme in ("postgres", "postgresql"):
        # Replace scheme with postgresql+asyncpg
        os.environ["DATABASE_URL"] = urlunparse(parsed._replace(scheme="postgresql+asyncpg"))
else:
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain"
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MARKET_DATA_URL", "")
os.environ.setdefault("MARKET_DATA_API_KEY", "")

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("POSTGRES_USER", "test-postgres-user")
os.environ.setdefault("POSTGRES_PASSWORD", "test-postgres-password")
os.environ.setdefault("POSTGRES_DB", "test-postgres-db")
os.environ.setdefault("MINIO_ACCESS_KEY", "test-minio-access-key")
os.environ.setdefault("MINIO_SECRET_KEY", "test-minio-secret-key")
os.environ.setdefault("MINIO_BUCKET", "test-minio-bucket")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
