# Secret Audit — 2026-12-20 (AUT-858)

Scope: all company secrets (Paperclip secret store, Git repositories, CI
controls, agent configuration). No secret values are recorded in this report.

## Summary

| Area | Result |
|------|--------|
| Paperclip secret store | 99 active secrets, 0 unbound, 103 versions, 8 access events (all success), 0 pending proposals |
| Rotation age | Oldest active secret created 2026-10-31 (49 days) — within 90-day policy; none overdue |
| Git tree + history (`autobrain`) | gitleaks v8.18.1 clean on working tree and full `origin/main` history |
| GitHub secret scanning | Enabled (with push protection) on all 10 eligible public repos; 0 open alerts |
| CI secret gate (`autobrain`) | `security-pr-gate.yml` gitleaks job green on `main` (run 50604141096, 2026-12-20 08:52 UTC) |
| Agent configuration | **Exposed shared SSH password found** in 15 agent instruction files; plaintext scrubbed, rotation tracked in AUT-1561 |

## Finding F-1 — Shared SSH password in agent instructions (HIGH)

- One plaintext SSH password was hardcoded in 15 agent `AGENTS.md` instruction
  files (and their synced file-sync snapshots). Its SHA-256 fingerprint matched
  three Paperclip secrets, proving credential reuse across:
  `devbox_ssh_password`, `gh_runner_vm2_password`, `host_esxi_password`.
- The same password granted admin-class access to the DevBox (`10.0.3.39`),
  `gh-runner-vm2`, and the ESXi host, and was propagated into model prompts.
- Remediation completed this pass: the literal password was removed from all
  235 instruction/snapshot files and replaced with guidance to fetch
  `devbox_ssh_password` on demand from the Paperclip secret store.
- Rotation is **not** complete until the three live account passwords are
  changed and the Paperclip secret versions updated. Tracked in **AUT-1561**
  (DevOps Engineer). Treat all three credentials as compromised.

## Finding F-2 — GitHub secret scanning disabled on public repos (MEDIUM)

- GitHub native secret scanning was only enabled on `autobrain` and
  `autobrain-market-data-api`; 10 other public repos had it disabled.
- Enabled secret scanning + push protection on: `autobrain-mobile`,
  `autobrainservice-website`, `paperclip`, `ci-watchdog`, `rego-lookup-api`,
  `autobrain-dongle-server`, `autobrain-backup`, `autobrain-shop-website`,
  `autobrain-backup-agent` (plus `autobrain-market-data-api`). All report 0
  open alerts after enabling.
- GitHub rejects secret scanning on private repos on the free plan (HTTP 422).
  CI-based gitleaks coverage for active private repos is tracked in
  **AUT-1560** (DevOps Engineer).

## Finding F-3 — Repository exposure audit (CLEAN)

- `gitleaks detect --config=.gitleaks.toml` on `origin/main` full history:
  no findings (rc=0). Working tree scan: no findings.
- GitHub secret-scanning alerts across all enabled repos: 0 open.
- `.env`, `*.pem`, `*.key`, `secrets/` remain gitignored; `.env.example` and
  Kubernetes manifests contain placeholders only.

## Paperclip secret inventory

- 99 active secrets, all with at least one binding (1094 bindings total).
- All created 2026-10-31; `last_rotated_at` equals creation (49 days ago) —
  inside the 90-day rotation window defined in
  [secret-rotation.md](../runbooks/secret-rotation.md).
- 8 `secret_access_events`, all `success` (7 agent API reads, 1 routine).
- Historical versions present for `discord_updates_reporter_webhook` (v1–v4),
  `integrations_buffer_api-token` (v2), `App Store Connect API Key` (v1),
  `master.key` (v1), `decision-signing.key` (v1), routine secrets (v1);
  the remaining secrets are on v1.
- DB password in the runtime `DATABASE_URL` did not match any stored secret
  fingerprint (injected at runtime, not exposed in Git).

## Automated secret scanning in CI

- `security-pr-gate.yml` runs gitleaks v8.18.1 directly on:
  - `pull_request` — scans `base.sha..HEAD` (fail-closed fallback to full scan)
  - `push` to `main` — full main history sweep
  - `workflow_dispatch` — all-refs sweep for incident triage
  - redacts findings, emits annotations, uploads JSON report artifact.
- GitHub native secret scanning + push protection enabled on all eligible
  public repos; private repos covered by AUT-1560.

## Follow-ups

| Issue | Owner | Action |
|-------|-------|--------|
| AUT-1561 | DevOps Engineer | Rotate DevBox / gh-runner-vm2 / ESXi passwords + update 3 Paperclip secrets |
| AUT-1560 | DevOps Engineer | Add gitleaks CI workflow to active private repos |

Next audit: 2027-03-20 (quarterly) or when a secret-scanning alert fires.
