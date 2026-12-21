# Security

Security posture, secrets policy, incident runbooks.

## Document List

| Document | Purpose |
|----------|---------|
| [secret-file-pattern.md](./secret-file-pattern.md) | Secret-file pattern (`*_FILE` suffix) for secure credential injection in Docker Compose and Kubernetes |
| [security.md](./security.md) | Security considerations (MFA, roles, admin provisioning) |

**Note:** Per-instance secrets, API keys, and internal deployment endpoints are stored in Outline (internal-only). Public repo mirrors are always sanitised.
