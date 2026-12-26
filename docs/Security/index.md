# Security

Security posture, secrets policy, incident runbooks.

## Document List

| Document | Purpose |
|----------|---------|
| [secret-file-pattern.md](./secret-file-pattern.md) | Secret-file pattern (`*_FILE` suffix) for secure credential injection in Docker Compose and Kubernetes |
| [security.md](./security.md) | Security considerations (MFA, roles, admin provisioning) |
| [secret-audit-2026-12-20.md](./secret-audit-2026-12-20.md) | Secret exposure and rotation audit (AUT-858, 2026-12-20) |

## Runbooks

| Runbook | Purpose |
|---------|---------|
| [../runbooks/secret-rotation.md](../runbooks/secret-rotation.md) | Rotate secrets (JWT, API keys, passwords, database) |
| [../runbooks/incident-response.md](../runbooks/incident-response.md) | Incident classification, escalation, and resolution |

**Note:** Per-instance secrets, API keys, and internal deployment endpoints are stored in Outline (internal-only). Public repo mirrors are always sanitised.
