# Outline Wiki Sync Checklist — Phase 1 Documentation Refresh

**Date:** 2026-12-17  
**Status:** Ready for sync to AutoBrain collection in Outline

---

## New Documents (Require Creation in Outline)

| Repo Path | Outline Title | Collection | Priority |
|-----------|---------------|------------|----------|
| `docs/Engineering/mobile-app-split.md` | Mobile App Split — autobrain-mobile Repo Creation Guide | Engineering | High |
| `docs/Engineering/flutter-large-files-audit.md` | Flutter Large Files Audit — Phase 1 Modularisation | Engineering | High |

---

## Updated Documents (Require Update in Outline)

| Repo Path | Outline Title | Collection | Changes |
|-----------|---------------|------------|---------|
| `docs/Deployment-and-Infrastructure/container-consolidation-migration.md` | Container Consolidation — Migration Checklist | Deployment & Infrastructure | Added AUT-3810, AUT-3827, AUT-3944 completion; updated hosted stack to 9 containers |
| `docs/Engineering/deterministic-first-ai.md` | Deterministic-First AI Pattern | Engineering | Added AUT-3913/AUT-3914 references; immutable keys for diagnostics + service-prediction |
| `docs/Engineering/ai-router-integration.md` | AI Router Integration (9Router) | Engineering | Updated for consolidated backend (AI gateway on :8001) |

---

## Existing Documents (Verified Current — No Sync Needed)

| Repo Path | Outline Title | Collection | Verified |
|-----------|---------------|------------|----------|
| `docs/Engineering/ai/vector.md` | Vector Store Schema | Engineering | ✅ 2026-08-17 |
| `docs/Engineering/ai/vector-store-operations.md` | Vector Store Operations | Engineering | ✅ 2026-12-17 (AUT-4456) |
| `docs/Security/secret-file-pattern.md` | Secret-File Pattern (AUT-1533) | Security | ✅ 2026-11-28 |
| `docs/Deployment-and-Infrastructure/deployment-guide.md` | Deployment Guide | Deployment & Infrastructure | ✅ 2026-12-17 |
| `docs/Engineering/ai-router-integration.md` | AI Router Integration | Engineering | ✅ Updated |

---

## Sync Procedure

1. **For new documents:**
   - Create new page in Outline under correct collection
   - Copy markdown content from repo
   - Set canonical URL to repo file (for reference)

2. **For updated documents:**
   - Open existing Outline page
   - Replace content with repo version
   - Update "Last synced" timestamp in page properties

3. **Verification:**
   - Confirm all internal links work (relative paths)
   - Check code blocks render correctly
   - Verify images/diagrams display (if any)

---

## Collections Mapping

| Repo Directory | Outline Collection |
|----------------|-------------------|
| `docs/Company/` | Company |
| `docs/Engineering/` | Engineering |
| `docs/Deployment-and-Infrastructure/` | Deployment & Infrastructure |
| `docs/Security/` | Security |
| `docs/Testing-and-QA/` | Testing & QA |
| `docs/Marketing-and-Website/` | Marketing & Website |
| `docs/Finance/` | Finance |
| `docs/Business-Reviews/` | Business Reviews |

---

## Automation Note

Future: Add CI step to auto-sync on merge to `main` (requires Outline API token).

```yaml
# .github/workflows/sync-outline.yml (proposed)
name: Sync Docs to Outline
on:
  push:
    branches: [main]
    paths:
      - 'docs/**/*.md'
jobs:
  sync:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Sync to Outline
        env:
          OUTLINE_API_TOKEN: ${{ secrets.OUTLINE_API_TOKEN }}
        run: |
          # Script to push changed .md files to Outline API
          python scripts/sync-outline.py
```

---

## Related Issues

- Phase 1 Documentation Refresh: AUT-2004 (parent)
- Mobile app split: AUT-XXXX (child)
- Flutter modularisation: AUT-XXXX (child)