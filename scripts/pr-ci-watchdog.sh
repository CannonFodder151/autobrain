#!/usr/bin/env bash
# pr-ci-watchdog.sh — AUT-649 PR/CI Watchdog routine.
#
# Triggered by .github/workflows/pr-ci-watchdog.yml on workflow_run completion
# (conclusion=failure). Per failed run:
#   1. Fetch job logs from the GitHub Actions API
#   2. Find or create the GitHub issue for this workflow+branch (dedupe)
#   3. Find or create the Paperclip execution issue to wake the owner agent
#   4. Add postmortem template + MTTR labels to the GitHub issue
#   5. Set GitHub Action outputs (github_issue_url, paperclip_issue_url)
#
# AUT-1619: repeated failures for the same workflow+branch update the existing
# open issue (GitHub + Paperclip) instead of creating a new issue each run.
# Rate-limited by PR_CI_WATCHDOG_RATE_LIMIT_SECONDS (default 1800s / 30 min).
#
# Env (provided by the workflow):
#   FAILED_RUN_ID, FAILED_RUN_URL, FAILED_WORKFLOW, FAILED_BRANCH,
#   FAILED_SHA, FAILED_REPO
#   PAPERCLIP_API_URL, PAPERCLIP_COMPANY_ID
#   GH_TOKEN, PR_CI_WATCHDOG_WEBHOOK_SECRET, DISCORD_REPORT_WEBHOOK
#   PR_CI_WATCHDOG_RATE_LIMIT_SECONDS (optional, default 1800)
set -euo pipefail

: "${FAILED_RUN_ID:?FAILED_RUN_ID required}"
: "${FAILED_RUN_URL:?FAILED_RUN_URL required}"
: "${FAILED_WORKFLOW:?FAILED_WORKFLOW required}"
: "${FAILED_BRANCH:?FAILED_BRANCH required}"
: "${FAILED_SHA:?FAILED_SHA required}"
: "${FAILED_REPO:?FAILED_REPO required}"
: "${PAPERCLIP_API_URL:?PAPERCLIP_API_URL required}"
: "${PAPERCLIP_COMPANY_ID:?PAPERCLIP_COMPANY_ID required}"
: "${GH_TOKEN:?GH_TOKEN required}"

RATE_LIMIT_SECONDS="${PR_CI_WATCHDOG_RATE_LIMIT_SECONDS:-1800}"
case "$RATE_LIMIT_SECONDS" in
  ''|*[!0-9]*) RATE_LIMIT_SECONDS=1800 ;;
esac

# --- helpers ---------------------------------------------------------------

gh_api() {
  # Call the GitHub REST API with the repo-scoped token.
  gh api -H "Authorization: Bearer $GH_TOKEN" "$@"
}

log() { echo "[pr-ci-watchdog] $*"; }

now_iso() { date -u +%Y-%m-%dT%H:%M:%SZ; }

is_within_rate_limit() {
  python3 - "$1" "$RATE_LIMIT_SECONDS" <<'PY'
import sys
from datetime import datetime, timezone

updated, limit = sys.argv[1], int(sys.argv[2])
try:
    ts = datetime.fromisoformat(updated.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - ts).total_seconds()
    sys.exit(0 if 0 <= age < limit else 1)
except Exception:
    sys.exit(1)
PY
}

# Map a failed workflow name to the agent that should own its fix.
owner_agent_for_workflow() {
  case "$1" in
    "Backend tests"|"Backend — pytest smoke (model metadata + alembic heads)"|"AI tests") echo "Backend Engineer" ;;
    "PR Checks") echo "Frontend Engineer" ;;
    "Security — PR gate (secrets, IaC, deps, flutter)"|"Security — full-resolution dependency scan"|"Security — rego-lookup-api PR dependency gate"|"Security — base image CVE scan (trivy)") echo "Security Officer" ;;
    "Publish images to Docker Hub"|"Build hosted images (multi-arch)"|"Build Shop images (private registry)"|"Upgrade instance chain (AUT-4982)"|"Build rego-lookup-api arm64 (native)"|"Pipeline stages (demo -> default -> hosted)") echo "DevOps Engineer" ;;
    "Compose structural checks") echo "Platform Engineer" ;;
    "Sync mobile app") echo "Mobile Release Engineer" ;;
    "Visual regression (desktop 1280/1440/1920)") echo "Frontend Engineer" ;;
    "Code Review") echo "Code Reviewer" ;;
    *) echo "DevOps Engineer" ;;
  esac
}

# Map agent name to Paperclip agent ID for issue assignment (wake agent).
agent_id_for_agent() {
  case "$1" in
    "DevOps Engineer") echo "6764b91c-3ed1-4a04-89b1-0395f72dd31a" ;;
    "Backend Engineer") echo "d98f790f-a1f8-4cd6-b69c-f174f1df6df0" ;;
    "Frontend Engineer") echo "cb213090-e7da-42b8-8e6c-98b1cc958296" ;;
    "Security Officer") echo "8724e44a-dbe4-4c8b-88a0-cc869ec5d245" ;;
    "Platform Engineer") echo "ed65484d-9f28-44f7-93e9-564d52d8536a" ;;
    "Mobile Release Engineer") echo "94fa93b9-0f26-44a2-bd87-4595acbed593" ;;
    "QA Lead") echo "0b3e4293-cfc2-44dd-8864-037a0c155802" ;;
    "Code Reviewer") echo "96ffe367-8c47-47ac-9283-f12d36a7a2ba" ;;
    "Documentation Manager") echo "a1f18cce-8e16-46b2-a427-d7f374a97488" ;;
    "CTO") echo "96ee06bb-8a7f-4d71-99bf-7173a9c11dff" ;;
    "CEO") echo "327762e1-6833-4ccc-8582-8e5635499b5e" ;;
    "Founding Engineer") echo "991b8240-4f16-4aca-9d9e-1f2cc74afd8d" ;;
    "SEO Designer") echo "964e9131-3341-4a5f-b599-ad7499a5a012" ;;
    "Discord Integration Engineer") echo "cc38e088-7a39-4629-a9b1-50fb9a34830b" ;;
    "CFO") echo "cdb579f8-7a32-4cd0-8f27-df58962cd4ba" ;;
    "Critical Reviewer") echo "79bffa06-a7ad-419c-88e9-071604918e60" ;;
    "Strategic Director") echo "5aae4f23-1778-4a3e-bde9-cbbf79636f84" ;;
    *) echo "" ;;
  esac
}

# --- step 1: gather failure details ----------------------------------------

log "Gathering failure details for run $FAILED_RUN_ID ($FAILED_WORKFLOW)"

# List jobs for the failed run to find the one(s) that failed.
jobs_json=$(gh_api "repos/$FAILED_REPO/actions/runs/$FAILED_RUN_ID/jobs" \
  --jq '.jobs[] | select(.conclusion=="failure") | {id, name, steps: [.steps[] | select(.conclusion=="failure") | {name, number}]} | @json' 2>/dev/null || echo "")

if [ -z "$jobs_json" ]; then
  log "No failed jobs found via jobs API; checking run conclusion directly"
  run_conclusion=$(gh_api "repos/$FAILED_REPO/actions/runs/$FAILED_RUN_ID" --jq '.conclusion' 2>/dev/null || echo "failure")
  log "Run conclusion: $run_conclusion"
fi

# Collect failed step names for the issue body.
failed_steps=""
while IFS= read -r line; do
  [ -z "$line" ] && continue
  job_name=$(echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['name'])")
  steps=$(echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); print(', '.join(s['name'] for s in d['steps']))")
  failed_steps+="  * Job: $job_name — failed steps: $steps"$'\n'
done <<< "$jobs_json"

# --- step 2: fetch logs for failed steps -----------------------------------

log "Fetching job logs"
log_section="### Failed Jobs & Logs
$(date -u +%Y-%m-%dT%H:%M:%SZ) UTC

Workflow: **$FAILED_WORKFLOW**
Branch: **$FAILED_BRANCH**
SHA: **$FAILED_SHA**
Run: [#$(echo "$FAILED_RUN_URL" | sed 's#.*/actions/runs/##')]($FAILED_RUN_URL)

"

# Append per-step logs (truncated to keep issue body manageable).
while IFS= read -r line; do
  [ -z "$line" ] && continue
  job_id=$(echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['id'])")
  job_name=$(echo "$line" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['name'])")
  log_section+="
#### Job: $job_name (id: $job_id)

"
  # Try to download the full job log (gh api follows the redirect to the log URL).
  if log_text=$(gh_api "repos/$FAILED_REPO/actions/jobs/$job_id/logs" 2>/dev/null); then
    # Truncate to last 300 lines to avoid bloating the issue.
    log_section+='```text'
    log_section+="
$(echo "$log_text" | tail -n 300)
"
    log_section+='```'
  else
    log_section+="*Log fetch failed for job $job_id*"
  fi
done <<< "$jobs_json"

# --- step 3: dedupe lookup / create or update GitHub issue ----------------

OWNER_AGENT=$(owner_agent_for_workflow "$FAILED_WORKFLOW")
# Stable title is the dedupe key (workflow+branch); commit SHA moves to body.
ISSUE_TITLE="[CI Failure] $FAILED_WORKFLOW failed on $FAILED_BRANCH"

# Build the issue body with postmortem template.
ISSUE_BODY=$(cat <<ISSUEBODY
## CI Failure: $FAILED_WORKFLOW

**Detected:** $(now_iso) UTC
**Workflow:** $FAILED_WORKFLOW
**Branch:** $FAILED_BRANCH
**Commit:** [$FAILED_SHA]($FAILED_RUN_URL/commit/$FAILED_SHA)
**Run:** [#$(echo "$FAILED_RUN_URL" | sed 's#.*/actions/runs/##')]($FAILED_RUN_URL)
**Owner Agent:** $OWNER_AGENT

$log_section

---

### Postmortem Template

\`\`\`
## Incident Summary
- **What failed:** $FAILED_WORKFLOW on branch $FAILED_BRANCH
- **When:** $(now_iso) UTC
- **Detected by:** PR/CI Watchdog (automated)
- **Severity:** TBD
- **Impact:** TBD

## Root Cause
TBD — owner agent to complete.

## Immediate Fix
TBD

## Prevention
TBD

## MTTR
- **Detection time:** $(now_iso) UTC
- **Resolution time:** TBD
- **MTTR:** TBD
\`\`\`

---

### Labels for MTTR tracking
- \`ci-failure\` — this issue tracks a CI failure
- \`mttr:open\` — MTTR clock is running (resolved when closed)
- \`watchdog:auto-created\` — created by PR/CI Watchdog automation

cc: @$OWNER_AGENT
ISSUEBODY
)

# Look for an existing open issue for this workflow+branch. Match the stable
# title and legacy "@ <sha>" titles so pre-AUT-1619 duplicates are reused.
EXISTING_GH_NUMBER=""
EXISTING_GH_URL=""
EXISTING_GH_UPDATED=""
EXISTING_GH_TITLE=""
if gh_issues_json=$(gh issue list \
  --repo "$FAILED_REPO" \
  --state open \
  --label "ci-failure" \
  --limit 500 \
  --json number,title,url,updatedAt 2>/dev/null); then
  existing_github=$(printf '%s' "$gh_issues_json" | python3 -c '
import json, sys

stable, workflow, branch = sys.argv[1], sys.argv[2], sys.argv[3]
prefix = f"[CI Failure] {workflow} failed on {branch}"
try:
    issues = json.load(sys.stdin)
except Exception:
    issues = []
matches = [
    i for i in issues
    if isinstance(i, dict) and (
        i.get("title") == stable
        or (i.get("title") or "").startswith(prefix + " @ ")
    )
]
matches.sort(
    key=lambda i: (i.get("title") == stable, i.get("updatedAt") or ""),
    reverse=True,
)
if matches:
    m = matches[0]
    print("\t".join(str(m.get(k, "")) for k in ("number", "url", "updatedAt", "title")))
' "$ISSUE_TITLE" "$FAILED_WORKFLOW" "$FAILED_BRANCH" 2>/dev/null || true)
  if [ -n "$existing_github" ]; then
    IFS=$'\t' read -r EXISTING_GH_NUMBER EXISTING_GH_URL EXISTING_GH_UPDATED EXISTING_GH_TITLE <<< "$existing_github"
  fi
fi

RATE_LIMITED=0
GITHUB_ISSUE_CREATED=0
if [ -n "$EXISTING_GH_NUMBER" ]; then
  if [ "$RATE_LIMIT_SECONDS" -gt 0 ] && is_within_rate_limit "$EXISTING_GH_UPDATED"; then
    RATE_LIMITED=1
    log "Rate-limited: GitHub issue #$EXISTING_GH_NUMBER for '$FAILED_WORKFLOW' on '$FAILED_BRANCH' updated within ${RATE_LIMIT_SECONDS}s; skipping"
    GITHUB_ISSUE_URL="$EXISTING_GH_URL"
    GITHUB_ISSUE_NUMBER="$EXISTING_GH_NUMBER"
  else
    log "Updating existing GitHub issue #$EXISTING_GH_NUMBER (dedupe by workflow+branch)"
    if ! gh issue comment "$EXISTING_GH_NUMBER" --repo "$FAILED_REPO" --body "$ISSUE_BODY" >/dev/null 2>&1; then
      log "WARNING: Failed to comment on existing GitHub issue #$EXISTING_GH_NUMBER"
    fi
    if [ "$EXISTING_GH_TITLE" != "$ISSUE_TITLE" ]; then
      gh issue edit "$EXISTING_GH_NUMBER" --repo "$FAILED_REPO" --title "$ISSUE_TITLE" >/dev/null 2>&1 \
        || log "WARNING: Failed to normalize GitHub issue title"
    fi
    GITHUB_ISSUE_URL="$EXISTING_GH_URL"
    GITHUB_ISSUE_NUMBER="$EXISTING_GH_NUMBER"
  fi
else
  log "Creating GitHub issue"
  # Use gh to create the issue.
  issue_create_out=$(gh issue create \
    --repo "$FAILED_REPO" \
    --title "$ISSUE_TITLE" \
    --body "$ISSUE_BODY" \
    --label "ci-failure" \
    --label "mttr:open" \
    --label "watchdog:auto-created" \
    2>&1) || {
    log "ERROR: gh issue create failed: $issue_create_out"
    exit 1
  }

  GITHUB_ISSUE_URL=$(echo "$issue_create_out" | tail -1)
  GITHUB_ISSUE_NUMBER=$(echo "$GITHUB_ISSUE_URL" | sed 's#.*/issues/##')
  GITHUB_ISSUE_CREATED=1
  log "GitHub issue created: $GITHUB_ISSUE_URL"
fi

# --- step 4: update or create Paperclip issue to wake the agent ------------

PAPERCLIP_OWNER_AGENT_ID="$(agent_id_for_agent "$OWNER_AGENT")"
if [ -z "$PAPERCLIP_OWNER_AGENT_ID" ]; then
  log "WARNING: No Paperclip agent ID for owner agent '$OWNER_AGENT'; issue will be unassigned"
fi

PAPERCLIP_ISSUE_TITLE="CI Failure: $FAILED_WORKFLOW on $FAILED_BRANCH"
PAPERCLIP_ISSUE_URL=""
PAPERCLIP_EXISTING_ID=""
PAPERCLIP_EXISTING_IDENTIFIER=""

if [ "$RATE_LIMITED" = "0" ] && [ -n "${PAPERCLIP_SERVICE_TOKEN:-}" ]; then
  # Dedupe Paperclip issues by stable title (same workflow+branch key).
  if paperclip_list=$(curl -sS --max-time 30 -G \
      "$PAPERCLIP_API_URL/api/companies/$PAPERCLIP_COMPANY_ID/issues" \
      -H "Authorization: Bearer $PAPERCLIP_SERVICE_TOKEN" \
      --data-urlencode "q=$PAPERCLIP_ISSUE_TITLE" \
      --data-urlencode "status=todo,in_progress,in_review,blocked" \
      --data-urlencode "limit=100" 2>/dev/null); then
    paperclip_match=$(printf '%s' "$paperclip_list" | python3 -c '
import json, sys

title = sys.argv[1]
try:
    data = json.load(sys.stdin)
except Exception:
    data = []
if isinstance(data, dict):
    data = data.get("issues", [])
matches = [
    i for i in data
    if isinstance(i, dict)
    and i.get("title") == title
    and i.get("status") not in ("done", "cancelled")
]
matches.sort(key=lambda i: i.get("updatedAt") or "", reverse=True)
if matches:
    m = matches[0]
    print("\t".join(str(m.get(k, "")) for k in ("id", "identifier", "updatedAt")))
' "$PAPERCLIP_ISSUE_TITLE" 2>/dev/null || true)
    if [ -n "$paperclip_match" ]; then
      IFS=$'\t' read -r PAPERCLIP_EXISTING_ID PAPERCLIP_EXISTING_IDENTIFIER _ <<< "$paperclip_match"
    fi
  fi
fi

if [ "$RATE_LIMITED" = "1" ]; then
  log "Rate-limited: skipping Paperclip update/create for '$PAPERCLIP_ISSUE_TITLE'"
elif [ -z "${PAPERCLIP_SERVICE_TOKEN:-}" ]; then
  log "PAPERCLIP_SERVICE_TOKEN not set — skipping Paperclip issue update/creation"
elif [ -n "$PAPERCLIP_EXISTING_ID" ]; then
  PAPERCLIP_ISSUE_URL="${PAPERCLIP_API_URL%/api}/issues/${PAPERCLIP_EXISTING_IDENTIFIER}"
  log "Updating existing Paperclip issue ${PAPERCLIP_EXISTING_IDENTIFIER} (dedupe by workflow+branch)"
  PAPERCLIP_UPDATE_BODY=$(cat <<PAPERUPDATE
New failure occurrence for this workflow+branch (reusing existing issue).

**GitHub Issue:** $GITHUB_ISSUE_URL
**Failed Workflow:** $FAILED_WORKFLOW
**Branch:** $FAILED_BRANCH
**Commit:** $FAILED_SHA
**Run URL:** $FAILED_RUN_URL
**Detected:** $(now_iso) UTC
PAPERUPDATE
)
  update_resp=$(curl -sS --max-time 30 -w "\n%{http_code}" \
    -X POST "$PAPERCLIP_API_URL/api/issues/$PAPERCLIP_EXISTING_ID/comments" \
    -H "Authorization: Bearer $PAPERCLIP_SERVICE_TOKEN" \
    -H "Content-Type: application/json" \
    -d "$(jq -nc --arg body "$PAPERCLIP_UPDATE_BODY" '{body:$body}')" 2>/dev/null) || update_resp=$'\n000'
  update_code=$(echo "$update_resp" | tail -1)
  if [ "$update_code" != "200" ] && [ "$update_code" != "201" ]; then
    log "WARNING: Failed to comment on existing Paperclip issue (HTTP $update_code)"
  fi
else
  log "Creating Paperclip execution issue to wake $OWNER_AGENT agent"
  PAPERCLIP_ISSUE_DESC=$(cat <<PAPERDESC
**GitHub Issue:** $GITHUB_ISSUE_URL
**Failed Workflow:** $FAILED_WORKFLOW
**Branch:** $FAILED_BRANCH
**Commit:** $FAILED_SHA
**Run URL:** $FAILED_RUN_URL
**Detected:** $(now_iso) UTC

This issue was auto-created by the PR/CI Watchdog (AUT-649).
Owner agent: $OWNER_AGENT
MTTR tracking: detection time $(now_iso) UTC.

Please triage, assign the correct owner, and close the linked GitHub issue when resolved.
PAPERDESC
)
  # Build jq args conditionally for assigneeAgentId (match auto-triage.py format)
  jq_args=(--arg title "$PAPERCLIP_ISSUE_TITLE" --arg desc "$PAPERCLIP_ISSUE_DESC" --arg status "todo" --arg priority "high")
  jq_filter='{title:$title,description:$desc,status:$status,priority:$priority,allowDuplicate:false}'
  if [ -n "$PAPERCLIP_OWNER_AGENT_ID" ]; then
    jq_args+=(--arg assigneeAgentId "$PAPERCLIP_OWNER_AGENT_ID")
    jq_filter='{title:$title,description:$desc,status:$status,priority:$priority,assigneeAgentId:$assigneeAgentId,allowDuplicate:false}'
  fi

  log "Calling Paperclip API to create issue for agent: $OWNER_AGENT ($PAPERCLIP_OWNER_AGENT_ID)"
  paperclip_resp=$(curl -sS --max-time 30 -w "\n%{http_code}" \
    -X POST "$PAPERCLIP_API_URL/api/companies/$PAPERCLIP_COMPANY_ID/issues" \
    -H "Authorization: Bearer $PAPERCLIP_SERVICE_TOKEN" \
    -H "Content-Type: application/json" \
    -d "$(jq -nc "${jq_args[@]}" "$jq_filter")" 2>/dev/null) || paperclip_resp=$'\n000'

  # Extract HTTP status code (last line) and response body
  http_code=$(echo "$paperclip_resp" | tail -1)
  paperclip_body=$(echo "$paperclip_resp" | sed '$d')

  log "Paperclip API response: HTTP $http_code"
  [ -n "$paperclip_body" ] && log "Paperclip API body: $paperclip_body"

  PAPERCLIP_ISSUE_IDENTIFIER=$(echo "$paperclip_body" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('identifier',''))" 2>/dev/null || echo "")
  if [ -n "$PAPERCLIP_ISSUE_IDENTIFIER" ]; then
    PAPERCLIP_ISSUE_URL="${PAPERCLIP_API_URL%/api}/issues/${PAPERCLIP_ISSUE_IDENTIFIER}"
    log "Paperclip issue created: $PAPERCLIP_ISSUE_URL"
    [ -n "$PAPERCLIP_OWNER_AGENT_ID" ] && log "Assigned to agent ID: $PAPERCLIP_OWNER_AGENT_ID"
  else
    log "WARNING: Paperclip issue creation failed (HTTP $http_code): $paperclip_body"
    # Try to extract error message
    error_msg=$(echo "$paperclip_body" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('error', d.get('message', 'Unknown error')))" 2>/dev/null || echo "Unknown error")
    log "Error detail: $error_msg"
  fi
fi

if [ "$RATE_LIMITED" = "0" ]; then
  # --- step 5: record MTTR tracking ------------------------------------------

  log "Recording MTTR tracking data"
  MTTR_FILE=".github/mttr-tracking.json"
  if [ -f "$MTTR_FILE" ]; then
    mttr_data=$(cat "$MTTR_FILE")
  else
    mttr_data='{"incidents":[],"summary":{}}'
  fi

  incident_json=$(jq -nc \
    --arg repo "$FAILED_REPO" \
    --arg run_id "$FAILED_RUN_ID" \
    --arg workflow "$FAILED_WORKFLOW" \
    --arg conclusion "failure" \
    --arg created_at "$(gh_api "repos/$FAILED_REPO/actions/runs/$FAILED_RUN_ID" --jq '.created_at' 2>/dev/null || echo "")" \
    --arg detected_at "$(now_iso)" \
    --arg issue_id "$GITHUB_ISSUE_NUMBER" \
    --arg owner_agent "$OWNER_AGENT" \
    --arg paperclip_issue_url "$PAPERCLIP_ISSUE_URL" \
    '{repo:$repo, run_id:($run_id|tonumber), workflow:$workflow, conclusion:$conclusion, created_at:$created_at, detected_at:$detected_at, issue_id:$issue_id, owner_agent:$owner_agent, paperclip_issue_url:$paperclip_issue_url, resolved_at:null, mttr_minutes:null, lead_time_minutes:null}')

  updated_mttr=$(echo "$mttr_data" | jq --argjson incident "$incident_json" '.incidents += [$incident]')
  echo "$updated_mttr" > "$MTTR_FILE"
  log "MTTR tracking recorded for issue #$GITHUB_ISSUE_NUMBER"

  # --- step 6: update new GitHub issue with Paperclip URL if created ---------

  if [ "$GITHUB_ISSUE_CREATED" = "1" ] && [ -n "$PAPERCLIP_ISSUE_URL" ]; then
    log "Updating GitHub issue with Paperclip issue URL"
    # Add Paperclip issue link to the issue body
    updated_body=$(echo "$ISSUE_BODY" | sed "s|cc: @$OWNER_AGENT|cc: @$OWNER_AGENT\n\n**Paperclip Issue:** $PAPERCLIP_ISSUE_URL|")
    gh issue edit "$GITHUB_ISSUE_NUMBER" --repo "$FAILED_REPO" --body "$updated_body" 2>/dev/null || log "WARNING: Failed to update GitHub issue with Paperclip URL"
  fi
fi

# --- step 7: set GitHub Action outputs -------------------------------------

echo "github_issue_url=$GITHUB_ISSUE_URL" >> "$GITHUB_OUTPUT"
echo "github_issue_number=$GITHUB_ISSUE_NUMBER" >> "$GITHUB_OUTPUT"
echo "paperclip_issue_url=$PAPERCLIP_ISSUE_URL" >> "$GITHUB_OUTPUT"
echo "owner_agent=$OWNER_AGENT" >> "$GITHUB_OUTPUT"
[ -n "$PAPERCLIP_OWNER_AGENT_ID" ] && echo "owner_agent_id=$PAPERCLIP_OWNER_AGENT_ID" >> "$GITHUB_OUTPUT"
echo "rate_limited=$RATE_LIMITED" >> "$GITHUB_OUTPUT"

log "Watchdog complete. GitHub issue: $GITHUB_ISSUE_URL"
[ -n "$PAPERCLIP_ISSUE_URL" ] && log "Paperclip issue: $PAPERCLIP_ISSUE_URL"
