# Upgrade Instance Runbook

## Overview
Upgrade a **single instance/tier** (Demo or Default) or apply a hotfix on Hosted
without a full multi-tier release. Use this when the normal release path is not
appropriate, or when re-promoting/re-deploying an already-built image.

Scope: one stack at a time — EP2 (Demo/Default, endpoint 2) or EP5 (Hosted,
endpoint 5). Data migrations run on backend boot, so a redeploy is a full
upgrade.

## When to use
- A hotfix is merged and built, but the next scheduled release window is later.
- Re-run after a failed/mismatched deploy to roll to a known-good or new tag.
- Manual re-promotion only; out-of-window Hosted deploys need board approval
  (AUT-5172 / AUT-2409).

## Prerequisites
- Code gate: the change is **merged to `main`** first; do not deploy an open PR.
- Target image/tag built and pushed (Docker Hub `:demo`/`:default` or GHCR `:hosted`).
- Portainer access: endpoint 2 (EP2) or endpoint 5 (EP5).
- Capture current stack env/ID; never wipe stack env when updating.

## Procedure — Demo / Default (Docker Hub)
1. Identify the stack: `autobrain-demo` (EP2 stack 73) or `autobrain-default`
   (EP2 stack 68). Confirm the target image tag in the compose file.
2. Portainer → Stacks → select stack → **Update** → set `pullImage: true`,
   **Prune: false**, preserve stack env.
3. Verify:
   - `curl -s https://<tier>/health | jq .version`
   - `./scripts/post-deploy-smoke.sh <BASE_URL>`
   - Exercise the new flow/feature on the tier, not just the version banner.
4. If healthy, record verification in the issue / `#updates`. Do **not** skip
   Demo → Default promotion rules for a normal release (this runbook is for a
   single-tier hotfix).

## Procedure — Hosted (GHCR, inline stack 122)
1. Build: let `build-hosted.yml` publish `:hosted` and bump the compose digest
   pins on `main`.
2. Sync the compose into the inline stack (`pullImage` alone is a no-op on
   digest-pinned stacks):
   ```bash
   python3 scripts/sync-compose-to-portainer.py \
     --stack autobrain-hosted --endpoint 5 --file docker-compose.hosted.yml
   ```
3. Verify drift (must exit 0; exit 7 = running stack does not match compose):
   ```bash
   python3 scripts/sync-compose-to-portainer.py --verify-only \
     --stack autobrain-hosted --endpoint 5 --file docker-compose.hosted.yml
   ```
4. Health + post-deploy smoke + feature check.

## Verify (all tiers)
| Check | Command | Pass |
|-------|---------|------|
| Backend health | `curl -s https://<tier>/health` | 200, `status:ok`, expected version |
| Ready probe | `curl -s -o /dev/null -w '%{http_code}' https://<tier>/ready` | 200 |
| Post-deploy smoke | `./scripts/post-deploy-smoke.sh <BASE_URL>` | exits 0 |
| Feature present | exercise new flow/endpoint | expected response/UI |

## Rollback
- Redeploy the previous image tag on the same stack (Portainer update, `pullImage:
  true`, `Prune: false`, preserve env). No data migration if the new migration
  is backward-compatible.
- Hosted: re-upload the previous pinned compose and re-run `--verify-only`.
- If a migration was non-rollback-safe, restore from a backup instead:
  [backup-restore.md](./backup-restore.md), then re-verify.

## Common failures
- `/health` 503: check boot logs for migrations/DB/MinIO errors
  (`docker compose logs --tail=100 backend`), DB credentials, and MinIO bucket.
- Portainer returns 200 but version unchanged: digest-pinned inline stack (EP5)
  — upload/compose sync + `--verify-only`; do not treat the 200 as evidence.
- Sync/verify exit codes: `3` stack env empty, `4` PUT rejected, `5` host-port
  orphan, `6` containers not healthy, `7` running stack does not match compose
  (see Deployment Guide).

## Related
- [Deploy Runbook](./deploy.md) — full multi-tier release
- [Deployment Guide](../Deployment-and-Infrastructure/deployment-guide.md) — stack 122 inline/digest-pinned detail + exit codes
- [Backup & Restore](./backup-restore.md) — disaster recovery
- [Secret Rotation](./secret-rotation.md) — rotating keys during upgrade
