# Deployment Guide

## Deployment order (promotion policy) — MANDATORY

When a new update is pushed out, roll it out in this exact order. Do not skip or
reorder a tier:

1. **Demo** — `demo.autobrainservice.app` (public, low-risk, demo account).
2. **Default** — `default.autobrainservice.app` (internal dev/default instance).
3. **Hosted** — `hosted.autobrainservice.app` (Oracle Cloud, prebuilt images).

Only promote to the next tier once the current one is verified healthy (startup,
health checks, key flows). A change never goes to Hosted without first passing
Demo and Default. A release is **NOT complete** until Hosted is verified last.
Source of truth: board directive AUT-107.

> **Hosted deploy window (AUT-2409 / AUT-5172).** The three-tier chain above is
> **in force again** — AUT-4982 restored Demo and Default to the automatic
> promotion path after AUT-2409 had paused them. Hosted remains the sensitive
> tier: it deploys in the nightly 03:00–04:00 AEST window, and an out-of-window
> hosted deploy needs explicit board approval. To honour the window, dispatch
> `deploy-instances.yml` with the `tiers` input scoped to Demo/Default, or to
> Hosted alone. Image-prune across EP2 + EP5 stays permitted. What must never
> happen is an unscoped **EP2 redeploy of Nathan's personal apps** (AUT-4502,
> below) — `upgrade-instances.sh` only ever touches the named AutoBrain stacks.
>
> **EP2 personal apps (AUT-4502) — do not touch.** EP2 (Portainer-Host) also
> runs Nathan's personal services (immich, pterodactyl, media/*arr, unifi,
> mealie, whoogle, draw.io, outline, n8n, grafana …). They are permanently in
> place: no migration, no consolidation, no pruning of their images, no EP2
> redeploy. Full inventory and rules:
> `docs/Deployment-and-Infrastructure/container-consolidation-migration.md`.

### Release checklist

Every release runs the gates below, in order. No gate may be skipped; a failed
gate blocks the release at that tier.

- [ ] 0. **Code gate** — every feature/PR for this release is **merged to `main`
      first**. Do NOT deploy, promote, or announce a feature whose PR is still
      open or unmerged.
- [ ] 1. **Demo** — update the EP2 `autobrain-demo` stack (`pullImage:true`);
      verify startup + `/health` + key flows.
- [ ] 2. **Default** — same for EP2 `autobrain`. Promote only once Demo is healthy.
- [ ] 3. **Hosted** — build via `build-hosted.yml`, then update the EP5 stack
      (`pullImage:true`); verify startup + `/health` + key flows. Scheduled runs
      are gated to the 03:00–04:00 AEST window. **The release is complete when
      this passes.**
- [ ] **Verify the feature is actually present** on each tier — exercise the
      flow (open the new screen, hit the new endpoint), not just the version
      banner.
- [ ] **Post-deploy prune** — run `scripts/prune-images.sh` to drop dangling
      build-layer images on EP2 (Portainer-Host) + EP5 (AutoBrain-Hosted).
      Deploys are the main source of dangling images (AUT-350); prune every
      release so ~30-70GB does not accumulate between weekly prunes.
      AUT-4502: EP2 also hosts Nathan's personal services (immich, pterodactyl,
      media/*arr, unifi, mealie, whoogle, draw.io, outline, n8n, grafana).
      Dangling-only pruning is mandatory — never widen to `prune -a`.
- [ ] **Post-deploy smoke** — run `scripts/post-deploy-smoke.sh <BASE_URL>
      [EXPECTED_FRONTEND_SHA]` instead of hand-rolled curls. It checks
      `/health`, `/flutter_bootstrap.js`, `POST /api/v1/auth/signup`, `/ready`
      and exits non-zero on any failure. AUT-4687: the previous ad-hoc payload
      omitted `display_name` and returned 422, which was misreported as a deploy
      failure on healthy auth.
- [ ] Note promotion order + verification result in the issue / `#updates`
      channel.

### Post-deploy smoke test spec

| Check | Endpoint | Pass |
|-------|----------|------|
| Backend health | `GET /health` | 200, `status:ok` |
| Frontend bundle | `GET /flutter_bootstrap.js` | SHA256 == expected SHA published by the deploy run (skip if unknown) |
| Signup round-trip | `POST /api/v1/auth/signup` | **201** with body `{"display_name":"QA Smoke","email":"qa.smoke.<epoch>@example.com"}` |
| Ready probe | `GET /ready` | 200 |

Signup contract (`docs/Engineering/api-spec.md`, `backend/app/schemas/auth.py`
`SignupRequest`): exactly two fields — `email` and `display_name` (1–120 chars).
**There is no `password` field**; the account is finished via the emailed setup
link. A payload of `{email, password}` returns 422 `Field required:
display_name` — that is a test-spec defect, not a deploy failure.
`scripts/test_post_deploy_smoke.py` fails if the script payload and the schema
ever drift apart again.

## Environment tiers

| Tier | URL | Host | Images |
|------|-----|------|--------|
| Demo | `demo.autobrainservice.app` | Portainer-Host | `cannonfodder151/autobrain-*:latest`, frontend `:demo` |
| Default | `default.autobrainservice.app` | Portainer-Host | Portainer stack `autobrain-default` (`docker-compose.default.yml`), all images digest-pinned |
| Hosted | `hosted.autobrainservice.app` | Oracle Cloud VM | `cannonfodder151/autobrain-*:hosted`, worker `:hosted` |

All three tiers run as standalone Portainer stacks with prebuilt images pulled
from Docker Hub / GHCR. Hosted is published behind Nginx Proxy Manager on the
Oracle VM; the stack frontend nginx exposes `:8086`.

## Deployment log

| Date | Version | Change | Verified |
|------|---------|--------|----------|
| 2026-09-30 | 9router 0.5.91 (digest efc6e88c…) | AUT-4503: EP2 9Router moved out of a loose `docker run` container into Portainer stack `9router` (id 128) from new `docker-compose.9router.yml`. Loose container stopped + removed; same image digest it was already serving (`:latest` = 0.5.91), same `/home/administrator/9Router:/app/data` bind, still `0.0.0.0:20128`. Added an `/api/health` healthcheck (the loose container had none). | Stack container `Up (healthy)`; `GET http://10.0.3.17:20128/api/health` → 200 `{"ok":true}`; `/v1/models` → 401 unauth (up, auth required); no other EP2 container lost its route. |
| 2026-08-27 | d946fe9 (PR #300, AUT-1673 paid-account gate) | Promote Demo → Default → Hosted (AUT-78) + Dev box, per AUT-1753. Hosted (83 EP5) `ghcr.io/...:hosted` (d946fe9 build, build-hosted run unblocked via AUT-1756). Demo (73 EP2) + Default (68 EP2) **repointed `:0.3.141`→`:latest`** — the pinned `:0.3.141` Docker Hub tag was stale/pre-merge (last push 2026-08-27T02:22) so it would NOT have carried d946fe9; `:latest` (13:17) does. Dev box (109 EP6) compose repointed `0.3.139`/`hosted-sha-4141…`→`ghcr.io/...:hosted`. Hosted backend env wired to dongle-server backchannel: added `DONGLE_SERVER_API_KEY: <redacted>` + `DONGLE_SERVER_URL: http://dongle-server:8012` (was missing → 503 "backchannel not configured"). PullImage:false after pre-pulling fresh images (proxy 60s timeout blocks blocking PullImage:true); hosted app containers force-recreated. | Hosted `/health` → v0.3.144, Demo/Default → v0.3.145 (both include d946fe9). Paid gate `GET /api/v1/dongle/firmware/latest` unauth → **401** (require_premium enforced). Backchannel `POST /api/v1/devices/verify` unauth → **401 "Invalid or missing internal API key"** (was 503 — now wired). **Dev box (109 EP6) BLOCKED**: stack stopped; EP6 `/run/secrets` only has minio keys — full secret set (postgres/redis/backend/ai/admin/dongle) never seeded, so backend crash-loops (`MINIO_ACCESS_KEY must be set`). Needs SSH + `scripts/seed-secrets.sh` + secret values (no `devbox_ssh_password` granted). |
| 2026-08-27 | v0.3.141 | Deploy order Demo → Default → Hosted (Portainer stacks 73/68 EP2, 83 EP5, `pullImage:true`). Docker Hub `cannonfodder151/autobrain-{backend,ai,frontend}:0.3.141` rebuilt on `ubuntu-latest` (self-hosted x64 runner busy with OCR review — temporary CI dispatch bypassed). ghcr.io `:hosted` manifest recreated from existing amd64+arm64 variants (build-hosted run cancelled mid-pipeline). Demo frontend ghcr `:demo` rebuilt. All redeploy guards verified: frontend `ipv4_address: 172.18.0.14`, `9router` bound to `127.0.0.1`, `9router-data` volume external, `SOCIAL_FEDERATION_HUB_URL` retained in backend env. | `/health` → 0.3.141 on all three tiers; pruned dangling images (EP2: 0.04GB reclaimed, EP5: 4.9GB reclaimed). |
| 2026-08-13 | v0.3.56 | Post-merge deploy of AUT-531 license deep-link (PR #100) + AUT-597 bounded social upload reads (PR #110). Deploy order Demo → Default → Hosted (Portainer stacks 73/68 EP2, 83 EP5, `pullImage:true`, backend/ai/market-data/frontend → `0.3.56`). Demo frontend ghcr `:demo` rebuilt from current main (workflow_dispatch, tag=demo). Pruned dangling images (EP2 ~940MB/51, EP5 ~640MB/4). | `/health` → `0.3.56` on all three tiers; hosted `/#/license` logged-out → login form (headless render); hosted `/auth/config` `license_enabled:true` + `/billing/pricing` → AUD plans (auth'd). Deep-link routing (`fragment=="license"` → LicenseScreen) present in all three deployed bundles. Logged-in headless render raced the Flutter engine's URL-fragment normalization (fragment cleared before async session restore) — flagged for real-browser QA confirm. |
| 2026-08-13 | v0.3.55 | Post-merge deploy of AUT-523 billing hardening (PR #107, merge `587b3e38`): `_apply_subscription` preserves entitlement for active subs on archived/unknown prices (no demote-to-free), `plan_for_user` infers plan from entitlement, `scripts/stripe-setup.py` refuses to archive prices with active subs. Merge conflict resolved (CHANGELOG only). Deploy order Demo → Default → Hosted (Portainer stacks 73/68 EP2, 83 EP5, `pullImage:true`); backend/ai/frontend/market-data `:0.3.55` (demo frontend ghcr `:demo`, default frontend `:default` rebuilt). No-orphan pre-check: live Stripe has 1 sub on the archived USD prices (status `canceled`), hosted DB has 0 users referencing archived USD ids. Pruned dangling images (EP2/EP5). | `/health` 0.3.55 on all three tiers; `/billing/pricing` → `currency: aud` (A$9 / A$19) on all three; license renders `A$` when `currency==aud` (`license_screen.dart`) |
| 2026-08-13 | v0.3.51 | Post-merge deploy of AUT-523 AUD subscription (PR #99, merge `763938f`) + AUT-532/539/540 co-published images. Deploy order Demo → Default → Hosted (Portainer stacks 73/68 EP2, 83 EP5, `pullImage:true`). Demo frontend ghcr `:demo` rebuilt at v0.3.51. Ran `scripts/stripe-setup.py` (with `transfer_lookup_key=True`, PR #105, merge `82d35d38`) against the live account: archived the 4 USD prices, created 4 AUD prices under the same lookup keys. Hosted stack `STRIPE_PRICE_*` env updated to AUD IDs (<REDACTED_PRICE_ID> / <REDACTED_PRICE_ID> / <REDACTED_PRICE_ID> / <REDACTED_PRICE_ID>). | `/billing/pricing` → `currency: aud` on all three tiers (was `usd`); live Stripe Checkout Session created from the hosted env price → `currency: aud`, `amount_total: 900` (A$9), price `aud` recurring monthly |
| 2026-08-13 | v0.3.41 | Post-merge deploy of AUT-501 My Builds (PR #87, merge `ea095d18`): `GET /social/my-posts` + `PATCH /social/posts/{id}` (owner-only edit, 404 for non-owners). Deploy order Demo → Default → Hosted. Backend/ai/market-data pinned to `:0.3.41` image tags (v0.3.42 was publishing concurrently — separate release, see AUT-508). Frontends: demo=ghcr `:demo` (v0.3.42 build, has My Builds), default=`:default`, hosted=`:0.3.41`. **Release-blocking schema drift fixed on the fly:** `social_server_config.last_event_sync` + `author_user_id` nullable on `social_likes`/`social_comments` were missing on ALL three DBs — `alembic upgrade head` fails on create_all-hybrid DBs (`n4p5q6r7s8t9` collides with pre-existing tables, bootstrap falls back to `create_all` which cannot add columns). Manual `ALTER TABLE` applied to all 3 DBs; proper migration-chain fix tracked in a follow-up issue. | `/health` 0.3.41 on all three tiers; My Builds verified on demo + hosted: `my-posts` returns caller-only posts, owner `PATCH` persists, non-owner `PATCH` → 404 `Post not found` |
| 2026-08-13 | v0.3.36 | Post-merge deploy of AUT-461 (PR #78, merge `058c886`): GitHub token removed from the server entirely — mobile release check now reads the public `mobile/latest.json` manifest unauthenticated. `GITHUB_TOKEN` deleted from config, all 3 compose files, and all 3 stack envs (Demo/Default EP2, Hosted EP5). Deploy order Demo → Default → Hosted, `pullImage:true`. | `/health` 0.3.36 on all three tiers; `/api/v1/version/mobile` → `reachable:true`, latest v0.3.33+68 (manifest) on all; no stack env carries GITHUB_TOKEN |
| 2026-08-13 | v0.3.34 | Post-merge deploy of AUT-442 security fix (PR #74, merge `79a6a851`): GitHub PAT dropped from public version checks. All tiers promoted Demo → Default → Hosted (Portainer stacks 73/68 EP2, 83 EP5, `pullImage:true`); `GITHUB_TOKEN` stack env untouched (classic PAT still in place until fine-grained token lands — see AUT-461). Pruned dangling images (EP2 5.2GB, EP5 8.5GB). | `/health` 0.3.34 on all three tiers; `/api/v1/version/mobile` → `reachable:true`, latest v0.3.33+68 (2026-08-13T04:05Z) |
| 2026-08-13 | v0.3.32 | Post-merge deploy after AUT-441 merge drive: all tiers promoted Demo → Default → Hosted (AUT-450). Includes alembic migration-chain fix (PR #70) — gps_samples reparented onto `k2l3m4n5o6p7`. Mobile release surfaced: `/api/v1/version/mobile` → `reachable:true`, latest v0.3.31+66. | `/health` 0.3.32 on all three tiers; mobile endpoint live (2026-08-13T02:31Z) |

## Stack services

| Service | Image | Notes |
|---------|-------|-------|
| postgres | `pgvector/pgvector:pg17` (pinned by digest) | healthcheck `pg_isready`; volume `postgres-data` |
| redis | `redis:7-alpine` | healthcheck `redis-cli ping`; volume `redis-data` |
| minio | `elestio/minio@sha256:25348a25...` | digest-pinned (AUT-1087); healthcheck `mc ready local`; volume `minio-data`; bucket auto-created + forced private via entrypoint (AUT-1242-C2, was the one-shot `minio-init` container); community mirror of official MinIO (upstream Docker Hub/quay images unavailable anonymously) |
| backend | `autobrain-backend:<tag>` | API on `:8000` (internal); **Celery worker+beat merged in** (AUT-3153); `/health` |
| ai | `autobrain-ai:<tag>` | AI gateway on `:8001` (internal); `/health` |
| frontend | `autobrain-frontend:<tag>` | nginx serves Flutter web + proxies `/api/*`, `/ws/*`, `/ai/*` |
| hub | `ghcr.io/cannonfodder151/autobrain-federation-hub:<tag>` | federation hub (Community Garage); built + pushed from the PRIVATE repo `autobrain-federation-hub` (board rev 8); deploy config only in this repo |

The backend registers with the hub via `SOCIAL_FEDERATION_HUB_URL` (default
`https://hub.autobrainservice.app`; override per stack). `SOCIAL_FEDERATION_HOSTED`
is `true` on the AutoBrain-Hosted stack (free bundled license, docs R5a) and
`false` on self-hosted/prod stacks (pays the $20/yr license). If the hub URL is
missing from the `backend` service env, Community Garage server registration
fails with `502 hub not configured` (AUT-532) — make sure the env reaches the
`backend` service on every redeploy.

Only the frontend publishes a port; all internal services stay on the Compose
network.

## Prerequisites

- Linux host with Docker 24+ and Docker Compose v2.
- 4 vCPU / 8 GB RAM minimum for the full stack.
- `.env` populated from `.env.example`.

## One-time server setup

```bash
sudo ./scripts/setup-server.sh <user>
```

## Deploy (dev, from source)

```bash
cp .env.example .env
docker compose up -d --build
```

Services:
- API docs: http://localhost:8000/docs
- AI gateway: http://localhost:8001/docs
- MinIO console: http://localhost:9001

## Deploy (hosted) — the upgrade path (AUT-1847)

**Always use the GitHub Actions runner on the Oracle VM** to build hosted
images (do NOT build locally). The `build-hosted.yml` workflow (on every merge
to `main`, or via `workflow_dispatch`) builds multi-arch images on the
self-hosted runners (x64 + ARM64 on the Oracle VM) and pushes them to ghcr.io
with the `:hosted` tag.

Deployment is **owned by the Deployment Lead**, not automatic (board direction,
AUT-1847): after `build-hosted.yml` (or `dockerhub-publish.yml` for Demo/Default)
completes, CI posts a Discord `#ops` notification (author "Deployment Lead")
that an image is published and ready to promote. The Deployment Lead then
triggers the `deploy-instances.yml` workflow (`workflow_dispatch`), which runs
the upgrade path:

1. `scripts/upgrade-instances.sh` redeploys each Portainer stack in promotion
   order (Demo → Default → Hosted) via
   `PUT /api/stacks/{id}?endpointId={ep}&pullImage=true`, preserving the stack
   env and volumes (`Prune: false`).
2. Each tier is health-checked (`/health`) before the next is promoted; a failed
   tier stops the rollout (AUT-107).
3. DB migrations run on backend boot, so a redeploy is a full upgrade.
4. `scripts/prune-images.sh` drops dangling images on EP2/EP5 after success.

```bash
# Manual run (any tier ordering / verification override):
./scripts/upgrade-instances.sh                       # promote all tiers
UPGRADE_DRY_RUN=1 ./scripts/upgrade-instances.sh     # resolve + health only
UPGRADE_TIERS="autobrain-hosted|5|https://hosted.autobrainservice.app/health|" \
  ./scripts/upgrade-instances.sh                     # Hosted only
```
Run it from the repo checkout on a host that can reach Portainer (the
`deploy-instances.yml` `upgrade` job does exactly this, with the
`PORTAINER_API_KEY`/`PORTAINER_URL` repo secrets injected by GitHub).
The job's `tiers` dispatch input is passed straight through as `UPGRADE_TIERS`;
leave it blank for the full chain.

Defaults stay `127.0.0.1` — `EXPOSE_LAN=0` means nothing is reachable off-host.
Never commit `BIND_ADDRESS=0.0.0.0` to a shared `.env`.

**Host-level firewall (required when `EXPOSE_LAN=1`):**

Docker publishing to `0.0.0.0` exposes the port on every interface. Lock the host
firewall to trusted LAN ranges only. Example with `ufw`:

```bash
# Allow LAN subnet only (adjust to your network)
sudo ufw allow from 192.168.1.0/24 to any port 8000 proto tcp   # backend
sudo ufw allow from 192.168.1.0/24 to any port 8001 proto tcp   # ai gateway
sudo ufw allow from 192.168.1.0/24 to any port 8080 proto tcp   # frontend
sudo ufw deny 8000                                                  # block WAN
sudo ufw deny 8001
sudo ufw deny 8080
```

Or with `iptables`:

```bash
sudo iptables -I INPUT -p tcp --dport 8000 -s 192.168.1.0/24 -j ACCEPT
sudo iptables -I INPUT -p tcp --dport 8001 -s 192.168.1.0/24 -j ACCEPT
sudo iptables -I INPUT -p tcp --dport 8080 -s 192.168.1.0/24 -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 8000 -j DROP
sudo iptables -A INPUT -p tcp --dport 8001 -j DROP
sudo iptables -A INPUT -p tcp --dport 8080 -j DROP
```

Verify after enabling:

```bash
# From a LAN device:
curl http://<dev-host-ip>:8000/health
# From WAN (should fail):
curl --connect-timeout 5 http://<dev-host-ip>:8000/health
```

Restore the default (localhost-only) when LAN testing is done:

```bash
sed -i 's/^EXPOSE_LAN=1/EXPOSE_LAN=0/; s/^BIND_ADDRESS=0.0.0.0/BIND_ADDRESS=127.0.0.1/' .env
docker compose up -d
```

## Deploy (hosted) — the upgrade path (AUT-1847)

**Always use the GitHub Actions runner on the Oracle VM** to build hosted
images (do NOT build locally). The `build-hosted.yml` workflow (on every merge
to `main`, or via `workflow_dispatch`) builds multi-arch images on the
self-hosted runners (x64 + ARM64 on the Oracle VM) and pushes them to ghcr.io
with the `:hosted` tag.

Deployment is **owned by the Deployment Lead**, not automatic (board direction,
AUT-1847): after `build-hosted.yml` (or `dockerhub-publish.yml` for Demo/Default)
completes, CI posts a Discord `#ops` notification (author "Deployment Lead")
that an image is published and ready to promote. The Deployment Lead then
triggers the `deploy-instances.yml` workflow (`workflow_dispatch`), which runs
the upgrade path:

1. `scripts/upgrade-instances.sh` redeploys each Portainer stack in promotion
   order (Demo → Default → Hosted) via
   `PUT /api/stacks/{id}?endpointId={ep}&pullImage=true`, preserving the stack
   env and volumes (`Prune: false`).
2. Each tier is health-checked (`/health`) before the next is promoted; a failed
   tier stops the rollout (AUT-107).
3. DB migrations run on backend boot, so a redeploy is a full upgrade.
4. `scripts/prune-images.sh` drops dangling images on EP2/EP5 after success.

```bash
# Manual run (any tier ordering / verification override):
./scripts/upgrade-instances.sh                       # promote all tiers
UPGRADE_DRY_RUN=1 ./scripts/upgrade-instances.sh     # resolve + health only
UPGRADE_TIERS="autobrain-hosted|5|https://hosted.autobrainservice.app/health|" \
  ./scripts/upgrade-instances.sh                     # Hosted only
```
Run it from the repo checkout on a host that can reach Portainer (the
`deploy-instances.yml` `upgrade` job does exactly this, with the
`PORTAINER_API_KEY`/`PORTAINER_URL` repo secrets injected by GitHub).
The job's `tiers` dispatch input is passed straight through as `UPGRADE_TIERS`;
leave it blank for the full chain.

Portainer stack updates pull images (`pullImage=true`) and recreate changed
services (AUT-372). This is intended so CI-published images reach the tier, and
it is safe for the frontend because the stack pins a static IP.

### Stack 122 (`autobrain-hosted`) is an INLINE, digest-pinned stack (AUT-5132)

`GET /api/stacks/122` returns `GitConfig: null` and `AdditionalFiles: null`:
the hosted stack was created by **uploading** a compose file, so Portainer stores
it and re-applies that stored copy **verbatim** on every update. It never reads
`docker-compose.hosted.yml` from `main`. Two consequences:

1. **`pullImage=true` alone is a no-op.** Every app image is pinned by digest
   (`ghcr.io/.../autobrain-backend:hosted@sha256:...`). A digest is immutable, so
   `docker compose pull` re-resolves the *same* image and the redeploy recreates
   the same container. The call returns 200 and nothing new ships. A reported
   successful redeploy is **not** evidence of a deploy on this stack.
2. **The stored compose can be stale.** If `docker-compose.hosted.yml` on `main`
   gained a hunk (e.g. the `alembic upgrade head` pre-step in PR #870) and the
   stored copy was never re-uploaded, the stack keeps recreating the *old*
   container command even on a successful pull.

The pins are not the bug — they are **mandated by the `security-pr-gate.yml`
"Pin guard"**, and `build-hosted.yml`'s `compose-pin` job runs
`scripts/update-compose-pins.py` to rewrite them to the digests it just
published and pushes the result to `main`, so the pin source does advance. What
makes the running stack track `main` is that same job: it bumps the pins, pushes,
then PUTs the file into stack 122. It used to be gated on
`steps.bump.outputs.changed == 'true'`, which meant a compose edit that did not
move a digest (the PR #870 `alembic upgrade head` pre-step) never reached the
stack — that gate is gone; the sync now runs on every build to `main`.

**The working deploy is upload + update, not redeploy.** This is what
`build-hosted.yml`'s "Sync updated compose into Portainer hosted stack" step
runs; run it by hand for a one-off:

```bash
# 1. Make sure main has the compose AND the fresh digest pins (bump job ran).
git fetch origin main && git checkout -B main origin/main
grep -n '@sha256' docker-compose.hosted.yml    # note the digests you expect

# 2. Upload the compose into the inline stack, pulling the new digests.
python3 scripts/sync-compose-to-portainer.py \
  --stack autobrain-hosted --endpoint 5 --file docker-compose.hosted.yml

# 3. Re-assert what is actually running (no PUT — verification only).
python3 scripts/sync-compose-to-portainer.py --verify-only \
  --stack autobrain-hosted --endpoint 5 --file docker-compose.hosted.yml
```

`--verify-only` compares each running container's **image digest**
(`/images/{id}/json` → `RepoDigests`) and its **command/entrypoint** against
what the compose declares, and exits **7** on drift. That is the only check that
distinguishes "deployed" from "recreated the same thing": `/health` and
`scripts/post-deploy-smoke.sh` both pass on a no-op redeploy. Exit codes: `3`
stack env empty, `4` PUT rejected, `5` host-port orphan, `6` containers not
healthy, `7` running stack does not match the compose.

Raw-API equivalent (if you must drive Portainer by hand):

```bash
# Preserve the stack env — reading it from /api/stacks/122/file sends Env: []
# and wipes every stack env var (AUT-4778).
STACK_ENV=$(curl -sS -H "X-API-Key: $PORTAINER_API_KEY" \
  "$PORTAINER_URL/api/stacks/122" | jq '.Env')
jq -n --rawfile compose docker-compose.hosted.yml --argjson env "$STACK_ENV" \
  '{StackFileContent: $compose, Env: $env, Prune: false}' \
| curl -sS -X PUT \
    "$PORTAINER_URL/api/stacks/122?endpointId=5&pullImage=true" \
    -H "X-API-Key: $PORTAINER_API_KEY" -H 'Content-Type: application/json' \
    --data-binary @-
```

Never judge a hosted deploy by the Portainer response code. Use step 3.

Quick eyeball of what the containers are actually running (this is the check
`post-deploy-smoke.sh` cannot make — it is black-box HTTP):

```bash
curl -s -H "X-API-Key: $PORTAINER_API_KEY" \
  "$PORTAINER_URL/api/endpoints/5/docker/containers/json?all=true" \
  | jq -r '.[]
      | select(.Labels["com.docker.compose.service"] != null)
      | "    \(.Labels["com.docker.compose.service"]) \(.ImageID)"'

# The assertion is against each image's RepoDigests, so compare the
# container's Image with the image record:
curl -s -H "X-API-Key: $PORTAINER_API_KEY" \
  "$PORTAINER_URL/api/endpoints/5/docker/images/sha256:<container-image>/json" \
  | jq -r '.RepoDigests[]'
```

Prerequisites for the Portainer API path to work (verified before relying on the
upgrade path):

- The Portainer agent on each endpoint must accept container start operations
  against the host Docker Engine. **HostED (EP5, Oracle VM) is currently blocked:
  its agent (2.39.5) sends a request body to `POST /containers/{id}/start` that
  Docker 29.6.1 rejects, and the agent's `/opt` bind is read-only, so redeploys
  leave containers in `created` state.** Assign the HostED infra repair to the
  Deployment team (agent upgrade to a 2.45-compatible version, or fall back to
  SSH `docker compose up -d` on the Oracle VM) — see AUT-1847.
- The HostED Portainer stack env must carry the required non-secret vars
  (`POSTGRES_USER`, `POSTGRES_DB`). `docker-compose.hosted.yml`
  now defaults the DB vars so a redeploy never fails at interpolation even if
  the env is incomplete. (AUT-5718: the CI triage receiver and its
  `CI_TRIAGE_*`/`PAPERCLIP_*` stack env wiring were removed — CI triage is
  woken by the Paperclip routine trigger fired from
  `ci-triage-webhook.yml` via the GitHub secret `CI_TRIAGE_WEBHOOK_URL`,
  so the stack no longer needs `PAPERCLIP_API_KEY` or
  `CI_TRIAGE_WEBHOOK_SECRET`.)
- Secret path (AUT-1853): `docker-compose.hosted.yml` defaults `SECRETS_DIR` to
  `/data/autobrain/secrets`. The HostED Portainer stack env should set
  `SECRETS_DIR=/data/autobrain/secrets` (or rely on the compose default); never
  `/opt/autobrain/secrets` — the snap dockerd masks `/opt` read-only. Before
  redeploying the HostED stack, provision + re-seed `/data/autobrain/secrets`
  (see docs/security.md "Oracle VM path migration (AUT-1853)"), then remove the
  legacy `autobrain-opt-guard.sh` `/opt` remount cron workaround.

### Nginx Proxy Manager + the hosted frontend (AUT-372)

Hosted sits behind a host-level Nginx Proxy Manager (`npm`) container that is
**on the same Compose network** and forwards to the frontend service name. npm
caches the resolved frontend container IP and does NOT re-resolve it (the
`resolver valid=10s` does not help on this host), so a recreated frontend with
a new IP returns 502 until npm is restarted.

Durable fix already applied to `docker-compose.hosted.yml` and the live
`autobrain-hosted` stack:

- the default network declares `subnet: 172.18.0.0/16` / `gateway: 172.18.0.1`
  (matches the live network, so compose never recreates it);
- the `frontend` service pins `ipv4_address: 172.18.0.14`.

Any frontend recreate keeps the same IP, so npm's cached value stays correct
and the site stays up with **no npm restart** (verified: full frontend container
recreate, site 200, npm untouched).

Rules:
- Do **not** remove the `networks` / `ipv4_address` block from the hosted
  compose.
- Do **not** point the npm proxy host at `<HOSTED_VM_IP>:8086` or the docker
  gateway IP: the Oracle host firewall drops hairpin/gateway traffic from npm
  (`EHOSTUNREACH`), so container-name forwarding to the static IP is the only
  stable target.
- npm, `9router`, and `rego-lookup` are attached to `autobrain-hosted_default`
  as external containers; never let compose try to recreate that network
  (marking it `external` or changing its IPAM fails or tears the stack down).

## 9Router: three instances, all stack-managed (AUT-4503)

There is no such thing as "the" 9Router. Each environment runs its own router
instance; they do not share config, keys or data.

| Instance | Endpoint | Portainer stack | Compose file | Reached as |
|----------|----------|-----------------|--------------|------------|
| EP2 (Portainer-Host, LAN) | 2 | `9router` (id 128) | `docker-compose.9router.yml` | `http://10.0.3.17:20128/v1` |
| EP5 (Oracle VM, hosted) | 5 | `autobrain-hosted` | `docker-compose.hosted.yml` (`9router` service) | `http://9router:20128/v1` (docker DNS) |
| EP6 (dev box) | 6 | — | — | dev stack points at the EP2 instance |

Until AUT-4503 the EP2 instance was a loose `docker run` container named
`9Router`, invisible to Portainer's stack view — no consistent update path and
no health signal. It is now the `9router` stack, created from
`docker-compose.9router.yml`. Verify the invariants with:

```bash
python3 scripts/check-9router-stack.py
```

Update it through the Portainer API (never SSH, never a local `docker compose`):

```bash
python3 scripts/sync-compose-to-portainer.py \
    --stack 9router --endpoint 2 --file docker-compose.9router.yml
```

Two things to not get wrong:

- **Do not rebind EP2 `:20128` to `127.0.0.1`.** Every LAN stack resolves
  `AI_ROUTER_URL` to `http://10.0.3.17:20128/v1`; a loopback bind breaks the
  backend/ai gateway silently.
- **Do not touch the data bind.** `/home/administrator/9Router:/app/data` holds
  the provider config, API keys, model catalog and sqlite DB from the original
  container. Repointing it starts a fresh, empty router.

Health: `GET http://10.0.3.17:20128/api/health` → `{"ok":true}` (the only
unauthenticated JSON endpoint; `GET /v1/models` returns 401 without a key, which
is the correct "up but authed" signal). The stack healthcheck polls `/api/health`
every 30s.

## Security: management surface lockdown (AUT-473)

The AutoBrain-Hosted VM (<HOSTED_VM_IP>) exposed several management/origin
surfaces directly to the internet. Fixed and enforced via compose:

- **`9router` (`:20128`)** — published on `0.0.0.0:20128` so it is reachable
  from the host's public interface. It is locked down by the host firewall
  (`fw-keeper`, see docs/security.md): ingress on `:20128` is allowed only from
  the allow-listed dev egress IP (`<DEV_EGRESS_IP>`) and the internal docker
  subnet (`172.18.0.0/16`); everything else is dropped. Backend/ai call it over
  the docker network (`http://9router:20128/v1`), which is unaffected by the host
  binding. The internal-subnet allow is required because backend consumes this
  service directly. Data volume `9router-data` is **external** (created by the
  original standalone container) — keep it external, never let compose create a
  fresh prefixed volume or the provider/API-key config is lost.
- **`frontend` origin (`:8086`)** — bound to `127.0.0.1` only. All client
  traffic goes through Cloudflare → npm (`:443`), which proxies to the frontend
  over the docker network. Never re-expose `8086` to `0.0.0.0`; that was a
  plaintext origin bypassing Cloudflare's WAF/rate limiting.
- **Port `:80`** — remediated (AUT-1744, hardened AUT-3234): a custom
  `default_server` block in `/data/nginx/custom/http.conf` returns
  `301 https://$host$request_uri`, so ALL plaintext `:80` traffic is redirected
  to HTTPS and the NPM "Default Site" welcome page is no longer served (kills
  the NPM version/CVE fingerprint). Both proxy hosts (`hosted.`,
  `hub.autobrainservice.app`) already have Force SSL, so their `:80` requests
  301 as well. The NPM admin UI (`:81`) stays locked down / not
  internet-exposed, so the fix lives in the custom config, not the DB.
  AUT-3234 added `more_clear_headers Server;` at the top of the same file to
  suppress the `Server: openresty` response header (CWE-200). The headers-more
  module is compiled into the NPM OpenResty image; `server_tokens off;` alone
  only strips the version number, not the product name.
- **TLS/HSTS** — confirmed: HSTS `max-age=31536000; includeSubDomains; preload`
  at the Cloudflare edge; origin `:443` serves TLS.
- **Residual (needs OCI security list)** — `:9001` Portainer agent must stay
  reachable from the central Portainer host; restrict the OCI ingress rule for
  `9001` to the Portainer host IP only. `22`/`443` remain open (SSH + TLS).

Redeploy rule: keep these localhost bindings and the external `9router-data`
volume in `docker-compose.hosted.yml` and the live stack; a stack deploy that
reverts them re-opens the exposed surface.

## Deploy (production, from source)

```bash
cp .env.example .env   # fill real values, especially SECRET_KEY + AI_ROUTER_URL
docker compose -f docker-compose.prod.yml up -d --build
```

Prod runs behind nginx on port 80:
- `/api/*` → backend
- `/ws/*`  → backend WebSocket
- `/ai/*`  → AI gateway
- `/`      → Flutter web build

### Web app (serve the Flutter build)

```bash
docker build -f docker/frontend/Dockerfile \
  --build-arg API_BASE_URL=http://<host>/api/v1 \
  --build-arg WS_BASE_URL=ws://<host>/ws \
  --build-arg CARTO_API_KEY="$CARTO_API_KEY" \
  -t autobrain-frontend:web .
docker create --name ab-web autobrain-frontend:web
docker cp ab-web:/usr/share/nginx/html ./web-dist
docker rm ab-web
docker compose -f docker-compose.prod.yml up -d nginx   # mounts ./web-dist
```

`CARTO_API_KEY` is **required** (AUT-4690): `docker/frontend/Dockerfile`
fails the build immediately when it is unset, and re-checks that the value
reached the compiled bundle. Export it (or read it from `.env`) before
building. A key-less build would ship the watermapped public basemap in
production.

## Over SSH

```bash
./scripts/deploy.sh <user>@<host>
```

## Migrations

First boot runs `python -m app.db.bootstrap` (Alembic, falling back to
`create_all`). Afterwards use Alembic:

> **Resolved (AUT-510) — create_all-hybrid DBs.** A DB that was ever bootstrapped
> via the `create_all` fallback (Alembic failure) has tables Alembic has never
> seen. From v0.3.43+ the social migrations are linear and idempotent:
> `n4p5q6r7s8t9` was reparented onto `a5b6c7d8e9f0` (fixing the two-head fork that
> made `alembic upgrade head` fail with "Multiple head revisions"), and every DDL
> op in `n4p5q6r7s8t9` / `p6q7r8s9t0u1` is guarded so already-present tables and
> columns are skipped. The v0.3.41 manual `ALTER TABLE`s are now no-ops.
>
> New columns on existing tables still require a real Alembic migration (never
> rely on `create_all` — it only creates missing *tables*).
>
> **Production must NEVER fall back to `init_db()`.** The bootstrap at
> `app/db/bootstrap.py` runs `alembic upgrade head`; if that fails (e.g. a
> broken migration like AUT-2482's `op.get_inspector()` crash on
> `aut1859_fuel_price_alerts.py`) it silently falls back to
> `Base.metadata.create_all`, which only emits *missing tables* — it cannot
> add new columns, partial unique indexes, or any DDL Alembic was meant to
> apply. The first symptom is a runtime `UndefinedColumnError` (e.g.
> `column notification_deliveries.user_id does not exist`) on a Celery task
> that reads the table — not at boot. If you ever see
> `alembic_failed_falling_back_to_create_all` in backend logs on a hosted
> environment, the deploy is broken: stop, fix the migration, re-run
> `alembic upgrade head` via the backend bootstrap path
> (`python -m app.db.bootstrap`), and verify the worker log carries
> `alembic_migrations_applied` on the next boot. Do not paper over it with
> `create_all`. Reproduce the broken state with
> `docker compose -f docker-compose.hosted.yml run --rm backend alembic
> upgrade head` from a workstation against a clone of the hosted DB
> (redacted secrets) before shipping a fix.

```bash
docker compose exec backend alembic revision --autogenerate -m "change"
docker compose exec backend alembic upgrade head
```

### Alembic stamp checklist (AUT-2065)

Never use `alembic stamp` to mask a missing-column mismatch. The canonical fix is
**`alembic upgrade head`** first; stamp only when the schema is verified correct.

Checklist before any `alembic stamp`:
- [ ] Run `alembic upgrade head` and confirm it succeeds.
- [ ] Verify required columns exist on the target table:
  ```bash
  docker compose exec backend psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
    "SELECT column_name FROM information_schema.columns WHERE table_name='<target_table>'"
  ```
- [ ] Only if the columns are present and `upgrade head` is clean, then `alembic stamp <revision>`.

This prevents the failure mode in AUT-2046 where `alembic stamp aut1819_fuel_type`
masked missing `vehicles.fuel_type` and `vehicles.rego_state` columns, causing
`/vehicles` 500 errors until manual `ALTER TABLE` was applied.

## Rollback

```bash
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml up -d --build   # pinned images
```

On Portainer: redeploy the previous stack definition / image tag. In a
migration, keep the old host running and flip DNS back to roll back — see
`server-migration.md`.

## Admin password rotation (AUT-5135)

The hosted super-admin account (`admin@autobrain.io`) is bootstrapped on first
start via `ADMIN_EMAIL` / `ADMIN_INITIAL_PASSWORD` (or `ADMIN_INITIAL_PASSWORD_FILE`).
That initial password is only used once — the bootstrap skips creation if the
account already exists. If the password is lost or must be rotated, use the
`admin_reset` CLI module inside the backend container. No SSH to the Oracle VM
is required; the command runs via Portainer's container exec.

### Prerequisites

- The new password must be staged as a secret file at
  `/data/autobrain/secrets/admin_new_password` on the Oracle VM (or wherever
  `SECRETS_DIR` points). This follows the existing `*_FILE` pattern
  (AUT-1533, `docker/lib-load-secrets.sh`).
- The Portainer stack env for `autobrain-hosted` must already have
  `ADMIN_EMAIL=admin@autobrain.io` (or the correct admin email) configured.

### Procedure (via Portainer UI)

1. Open Portainer → **Endpoints** → **5 = AutoBrain-Hosted** → **Containers**.
2. Find the `backend` container for the `autobrain-hosted` stack.
3. Click **Console** (or **Exec**) → start a shell (`/bin/sh` or `bash`).
4. Run the reset command:

```bash
# Inside the backend container
ADMIN_NEW_PASSWORD_FILE=/run/secrets/admin_new_password \
python -m app.db.admin_reset
```

The secret file is bind-mounted at `/run/secrets/admin_new_password` by the
`x-secrets` volume in `docker-compose.hosted.yml`. The command reads the
password from that file, hashes it with bcrypt, updates the admin user, and
increments `token_version` (revoking every existing session). Output is a JSON
line:

```json
{"user_id":"...","email":"admin@autobrain.io","status":"reset"}
```

**The new password is never logged.** Record the outcome in the issue / `#updates`
channel — do not paste the password anywhere.

### Procedure (via Portainer API)

```bash
# From a host that can reach Portainer (CI runner, dev box, etc.)
PORTAINER_URL=https://portainer.nathanmartina.com
PORTAINER_API_KEY=<secret>

# 1. Get the container ID for the hosted backend
CONTAINER_ID=$(curl -s -H "X-API-Key: $PORTAINER_API_KEY" \
  "$PORTAINER_URL/api/endpoints/5/docker/containers/json?filters=%7B%22label%22%3A%7B%22com.docker.compose.service%3Dbackend%22%3Atrue%7D%7D" \
  | jq -r '.[0].Id')

# 2. Create an exec instance
EXEC_ID=$(curl -s -X POST -H "X-API-Key: $PORTAINER_API_KEY" \
  "$PORTAINER_URL/api/endpoints/5/docker/containers/$CONTAINER_ID/exec" \
  -H "Content-Type: application/json" \
  -d '{"Cmd":["sh","-c","ADMIN_NEW_PASSWORD_FILE=/run/secrets/admin_new_password python -m app.db.admin_reset"],"AttachStdout":true,"AttachStderr":true}' \
  | jq -r '.Id')

# 3. Start the exec and capture output
curl -s -X POST -H "X-API-Key: $PORTAINER_API_KEY" \
  "$PORTAINER_URL/api/endpoints/5/docker/exec/$EXEC_ID/start" \
  -H "Content-Type: application/json" \
  -d '{"Detach":false,"Tty":false}'
```

### Verification

After reset, verify the new password works by logging in at
`https://hosted.autobrainservice.app` (or via `POST /api/v1/auth/login`).
The old password will no longer be accepted; all prior sessions are revoked.

### Security notes

- The new password file should be generated with a CSPRNG:
  `openssl rand -base64 32 > /data/autobrain/secrets/admin_new_password`
- After a successful reset, **delete or rotate the secret file** so it cannot
  be reused:
  `rm /data/autobrain/secrets/admin_new_password`
- The credential lives only in Paperclip secrets / the host secret file. It is
  never written to the database in plaintext, never logged, and never sent over
  the network.
- If the reset must be repeated, stage a new secret file with a new password
  and re-run the command.

