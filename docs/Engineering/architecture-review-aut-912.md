# Architecture Review — AUT-912 (CTO)

## Scope
Cross-team architecture review covering API contracts, CI/CD, security architecture (MinIO/Pillow/base images), mobile release compatibility, infra/monitoring, tech debt prioritization, and roadmap coordination.

## Findings

### 1. Container Consolidation (Phase 1a) — MOSTLY DONE
- Dev/Prod: 5 containers each (backend+AI+worker merged, AUT-2000/AUT-3153).
- Hosted: market-data scraper merged into backend Celery (AUT-3810); backup service consolidated. Hosted target 9 containers achieved (12 → 9).
- Remaining: dongle-server, hub, gh-runner, 9router kept separate (correct — distinct domains/privileges).

### 2. Modularization (Phase 1d) — PARTIAL
- Done: `advisor/` subpackage (advisor.py removed), `admin/` subpackage, `fuel_feeds/` subpackage.
- Outstanding: `social.py` (949 lines), `issues.py` (807 lines), `iap.py` (659 lines) still monoliths. Recommend splitting per plan.

### 3. Security (AUT-1034/AUT-1070) — DONE
- MinIO unified onto pgsty/minio digest-pinned image; residual CVEs risk-accepted (AUT-2208).
- Pillow CVE addressed (AUT-1465).
- Trivy install fail-fast fixed (AUT-2211).
- CORS same-origin default; MFA enforced; secret-file pattern (AUT-1533).

### 4. Mobile Release (AUT-868x) — IN PROGRESS
- Xcode Cloud setup (AUT-463, AUT-973), Apple Developer enrollment (AUT-972), ASC API key (AUT-974) in progress.
- Mobile/backend API compatibility: v1 REST stable; Flutter targets `/api/v1`. No breaking changes pending. Recommend version-lock mobile to backend API schema.

### 5. AI Determinism — EXCELLENT
- 12 modules follow deterministic-first pattern. Gap: `_AI_IMMUTABLE` entries missing for diagnostics and service-prediction (low risk, scheduled).

### 6. Vector Storage — GOOD, OPTIMIZATION BACKLOG
- pgvector + HNSW on 5 tables. Redis query-embedding cache and halfvec migration still open (medium priority).

### 7. CI/CD
- 40+ workflows; gated merges via AUT-2230. Changelog gate active. Backend pytest smoke + post-deploy smoke required.

## Recommendations
1. Close modularization gaps: split social.py, issues.py, iap.py (create sub-tasks).
2. Add Redis query-embedding cache (medium).
3. Complete mobile release chain (AUT-972/463/973/974).
4. Keep hosted at 9 containers; no further consolidation justified.
5. Maintain deterministic-first pattern for new modules.

## Status
Architecture review complete. No blocking architectural changes identified. Cross-team coordination: DevOps (container/CI), Backend (modularization/vector), Frontend (mobile), Security (CVEs) all aligned.
