"""AUT-1828: profile export projection allowlist (AUT-404 security audit).

`GET /auth/export` serialises the account + its vehicles. The export must stay
within its allowlist: it may carry the owner's own data, but never credential,
device-token, billing-token or third-party-webhook secrets. Other users' data
is unreachable by construction (vehicle-scoped tables are filtered to the
requester's owned vehicles).
"""

import os

os.environ.setdefault("ENVIRONMENT", "development")
os.environ["SECRET_KEY"] = "test-secret"
os.environ["POSTGRES_USER"] = "autobrain"
os.environ["POSTGRES_PASSWORD"] = "autobrain"
os.environ["POSTGRES_DB"] = "autobrain"
os.environ["MINIO_ACCESS_KEY"] = "autobrain"
os.environ["MINIO_SECRET_KEY"] = "autobrain"
os.environ["MINIO_BUCKET"] = "autobrain-assets"
os.environ["ADMIN_API_KEY"] = "x" * 32

from app.services.backup import (  # noqa: E402
    _PROFILE_SECRET_COLUMNS,
    _project_rows,
    serialize_user,
)


def test_secret_columns_excludes_safe_fields() -> None:
    # Secrets must be dropped...
    for secret in (
        "hashed_password",
        "mfa_secret",
        "token_version",
        "fcm_token",
        "discord_webhook_url",
        "stripe_customer_id",
        "iap_purchase_token",
        "iap_transaction_id",
    ):
        assert secret in _PROFILE_SECRET_COLUMNS, secret
    # ...and identity/functional fields must survive.
    for safe in ("id", "email", "display_name", "role", "pending", "max_vehicles"):
        assert safe not in _PROFILE_SECRET_COLUMNS, safe


def test_project_rows_strips_secrets_preserves_data() -> None:
    rows = [
        {
            "id": "u1",
            "email": "owner@example.com",
            "hashed_password": "SALT$hash",
            "mfa_secret": "JBSWY3DPEHPK3PXP",
            "fcm_token": "fcm-device-token",
            "display_name": "Owner",
            "role": "user",
            "pending": False,
        }
    ]
    projected = _project_rows(rows)
    assert len(projected) == 1
    row = projected[0]
    # Secrets are gone...
    for secret in ("hashed_password", "mfa_secret", "fcm_token"):
        assert secret not in row, secret
    # ...but identity + functional data is intact.
    assert row["id"] == "u1"
    assert row["email"] == "owner@example.com"
    assert row["display_name"] == "Owner"
    assert row["role"] == "user"
    # Input not mutated.
    assert "hashed_password" in rows[0]


def test_project_rows_empty_and_idempotent() -> None:
    assert _project_rows([]) == []
    rows = [{"id": "u1", "hashed_password": "x"}]
    once = _project_rows(rows)
    twice = _project_rows(once)
    assert twice == once
    assert "hashed_password" not in once[0]