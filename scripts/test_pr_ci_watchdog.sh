#!/usr/bin/env bash
# test_pr_ci_watchdog.sh — Self-check for the PR/CI Watchdog script.
#
#   ./scripts/test_pr_ci_watchdog.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WATCHDOG="$ROOT/scripts/pr-ci-watchdog.sh"
NOTIFY="$ROOT/scripts/pr-ci-watchdog-notify.sh"

W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT
cd "$W"
mkdir -p bin .github

# --- Mock gh (logs calls, serves state files) ---
cat > bin/gh <<'EOF'
#!/usr/bin/env bash
state="${MOCK_STATE:?MOCK_STATE required}"
printf 'gh %s\n' "$*" >> "$state/gh.log"
case "$*" in
  *"repos/test/repo/actions/runs/12345/jobs"*)
    printf '%s\n' '{"id":67890,"name":"pytest","steps":[{"name":"Run tests","number":1}]}'
    ;;
  *"repos/test/repo/actions/jobs/67890/logs"*)
    echo "Running tests..."
    echo "FAILED test"
    ;;
  *"repos/test/repo/actions/runs/12345"*)
    if [[ "$*" == *"created_at"* ]]; then
      echo "2026-11-22T11:55:00Z"
    else
      echo '{"conclusion": "failure"}'
    fi
    ;;
  "issue list"*)
    if [[ -f "$state/gh_issues.json" ]]; then
      cat "$state/gh_issues.json"
    else
      echo '[]'
    fi
    ;;
  "issue create"*)
    echo "https://github.com/test/repo/issues/42"
    ;;
  "issue comment"*|"issue edit"*)
    exit 0
    ;;
  *)
    echo '{}'
    ;;
esac
EOF
chmod +x bin/gh

# --- Mock curl (logs calls, serves Paperclip state) ---
cat > bin/curl <<'EOF'
#!/usr/bin/env bash
state="${MOCK_STATE:?MOCK_STATE required}"
printf 'curl %s\n' "$*" >> "$state/curl.log"
is_get=0
has_w=0
url=""
args=("$@")
for ((i=0; i<${#args[@]}; i++)); do
  case "${args[$i]}" in
    -G) is_get=1 ;;
    -w) has_w=1 ;;
    -d)
      i=$((i+1))
      printf '%s' "${args[$i]}" > "$state/last_post_body.json"
      ;;
    http*) url="${args[$i]}" ;;
  esac
done
if [ "$is_get" = 1 ]; then
  if [[ -f "$state/paperclip_list.json" ]]; then
    cat "$state/paperclip_list.json"
  else
    echo '[]'
  fi
  exit 0
fi
if [[ "$url" == *"/comments" ]]; then
  body='{"id":"comment-1"}'
  code=201
elif [[ "$url" == *"/issues" ]]; then
  body='{"identifier":"AUT-100","id":"pc-new"}'
  code=201
else
  body='{}'
  code=200
fi
if [ "$has_w" = 1 ]; then
  printf '%s\n%s\n' "$body" "$code"
else
  printf '%s\n' "$body"
fi
EOF
chmod +x bin/curl

export PATH="$W/bin:$PATH"
export PAPERCLIP_API_URL="https://paperclip2.nathanmartina.com"
export PAPERCLIP_COMPANY_ID="df33b840-b692-45ba-9a95-62d2341c95e6"
export GH_TOKEN="mock-token"
export PAPERCLIP_SERVICE_TOKEN="mock-paperclip-token"
export DISCORD_REPORT_WEBHOOK="https://n8n.nathanmartina.com/webhook/discord-report"
export PR_CI_WATCHDOG_WEBHOOK_SECRET="mock-webhook-secret"
export PR_CI_WATCHDOG_RATE_LIMIT_SECONDS="1800"
export FAILED_RUN_ID="12345"
export FAILED_RUN_URL="https://github.com/test/repo/actions/runs/12345"
export FAILED_WORKFLOW="Backend tests"
export FAILED_BRANCH="feature/test-branch"
export FAILED_SHA="abc123def456"
export FAILED_REPO="test/repo"

FAILURES=0
pass() { echo "  PASS: $*"; }
fail() { echo "  FAIL: $*"; FAILURES=$((FAILURES+1)); }

fresh_state() {
  rm -rf "$W/state" "$W/github_output"
  mkdir -p "$W/state"
  export MOCK_STATE="$W/state"
  export GITHUB_OUTPUT="$W/github_output"
}

# --- Test 1: owner_agent_for_workflow function ---
echo "==> Test: owner_agent_for_workflow maps workflows to agents"
sed -n '/^owner_agent_for_workflow()/,/^}/p' "$WATCHDOG" > "$W/owner_fn.sh"
source "$W/owner_fn.sh"

check_map() {
  local workflow="$1" expected="$2"
  local actual
  actual="$(owner_agent_for_workflow "$workflow")"
  if [[ "$actual" == "$expected" ]]; then
    pass "$workflow -> $expected"
  else
    fail "$workflow -> expected $expected, got $actual"
  fi
}

check_map "Backend tests" "Backend Engineer"
check_map "PR Checks" "Frontend Engineer"
check_map "Security — PR gate (secrets, IaC, deps, flutter)" "Security Officer"
check_map "Publish images to Docker Hub" "DevOps Engineer"
check_map "Compose structural checks" "Platform Engineer"
check_map "Sync mobile app" "Mobile Release Engineer"
check_map "Visual regression (desktop 1280/1440/1920)" "Frontend Engineer"
check_map "Unknown workflow" "DevOps Engineer"

# --- Test 1b: agent_id_for_agent maps agent names to Paperclip IDs ---
echo "==> Test: agent_id_for_agent maps agent names to Paperclip agent IDs"
sed -n '/^agent_id_for_agent()/,/^}/p' "$WATCHDOG" > "$W/agent_id_fn.sh"
source "$W/agent_id_fn.sh"

check_agent_id() {
  local agent="$1" expected="$2"
  local actual
  actual="$(agent_id_for_agent "$agent")"
  if [[ "$actual" == "$expected" ]]; then
    pass "$agent -> $expected"
  else
    fail "$agent -> expected $expected, got $actual"
  fi
}

check_agent_id "DevOps Engineer" "6764b91c-3ed1-4a04-89b1-0395f72dd31a"
check_agent_id "Backend Engineer" "d98f790f-a1f8-4cd6-b69c-f174f1df6df0"
check_agent_id "Platform Engineer" "ed65484d-9f28-44f7-93e9-564d52d8536a"
check_agent_id "Unknown agent" ""

# --- Test 2: First failure creates both issues ---
echo "==> Test: first failure creates GitHub + Paperclip issues"
fresh_state
output="$(bash "$WATCHDOG" 2>&1)" || true
if grep -q "issue create" "$W/state/gh.log" && grep -q "GitHub issue created: https://github.com/test/repo/issues/42" <<< "$output"; then
  pass "Watchdog creates GitHub issue when none exists"
else
  fail "Watchdog did not create GitHub issue. Output: $output"
fi
if grep -q "^github_issue_url=https://github.com/test/repo/issues/42$" "$GITHUB_OUTPUT" \
  && grep -q "^paperclip_issue_url=https://paperclip2.nathanmartina.com/issues/AUT-100$" "$GITHUB_OUTPUT" \
  && grep -q "^owner_agent=Backend Engineer$" "$GITHUB_OUTPUT" \
  && grep -q "^owner_agent_id=d98f790f-a1f8-4cd6-b69c-f174f1df6df0$" "$GITHUB_OUTPUT" \
  && grep -q "^rate_limited=0$" "$GITHUB_OUTPUT"; then
  pass "Outputs set for new issue"
else
  fail "Outputs missing/incorrect: $(cat "$GITHUB_OUTPUT")"
fi
if grep -q '"allowDuplicate":false' "$W/state/last_post_body.json" \
  && grep -q '"assigneeAgentId":"d98f790f-a1f8-4cd6-b69c-f174f1df6df0"' "$W/state/last_post_body.json"; then
  pass "Paperclip create payload includes assigneeAgentId + allowDuplicate:false"
else
  fail "Paperclip create payload wrong: $(cat "$W/state/last_post_body.json" 2>/dev/null || echo '(none)')"
fi

# --- Test 3: Repeated failure updates existing issues (no duplicates) ---
echo "==> Test: repeated failure updates existing GitHub + Paperclip issues"
fresh_state
cat > "$W/state/gh_issues.json" <<'JSON'
[{"number":77,"title":"[CI Failure] Backend tests failed on feature/test-branch @ abc123d","url":"https://github.com/test/repo/issues/77","updatedAt":"2026-01-01T00:00:00Z"}]
JSON
cat > "$W/state/paperclip_list.json" <<'JSON'
[{"id":"pc-uuid-1","identifier":"AUT-777","title":"CI Failure: Backend tests on feature/test-branch","status":"todo","updatedAt":"2026-01-01T00:00:00Z"}]
JSON
output="$(bash "$WATCHDOG" 2>&1)" || true
if grep -q "issue create" "$W/state/gh.log"; then
  fail "Watchdog still called gh issue create instead of updating"
else
  pass "No duplicate GitHub issue created"
fi
if grep -q "issue comment 77" "$W/state/gh.log" && grep -q "issue edit 77" "$W/state/gh.log"; then
  pass "Existing GitHub issue #77 updated + title normalized"
else
  fail "Existing GitHub issue not updated. gh log: $(cat "$W/state/gh.log")"
fi
if grep -q "POST https://paperclip2.nathanmartina.com/api/issues/pc-uuid-1/comments" "$W/state/curl.log"; then
  pass "Existing Paperclip issue reused via comment"
else
  fail "Paperclip existing issue not updated. curl log: $(cat "$W/state/curl.log")"
fi
if grep -q "/api/companies/.*/issues" "$W/state/curl.log" && grep -q "^curl -sS --max-time 30 -w" "$W/state/curl.log"; then
  # Only the GET list should hit the company issues endpoint; POST create must be absent.
  if grep -q "POST https://paperclip2.nathanmartina.com/api/companies" "$W/state/curl.log"; then
    fail "Paperclip create called despite existing issue"
  else
    pass "No duplicate Paperclip issue created"
  fi
fi
if grep -q "^github_issue_url=https://github.com/test/repo/issues/77$" "$GITHUB_OUTPUT" \
  && grep -q "^paperclip_issue_url=https://paperclip2.nathanmartina.com/issues/AUT-777$" "$GITHUB_OUTPUT"; then
  pass "Existing URLs emitted as outputs"
else
  fail "Existing URLs not emitted: $(cat "$GITHUB_OUTPUT")"
fi

# --- Test 4: Rate limit suppresses repeated update within window ---
echo "==> Test: rate limit suppresses repeated updates"
fresh_state
RECENT="$(python3 -c 'from datetime import datetime,timezone,timedelta; print((datetime.now(timezone.utc)-timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"))')"
cat > "$W/state/gh_issues.json" <<JSON
[{"number":88,"title":"[CI Failure] Backend tests failed on feature/test-branch","url":"https://github.com/test/repo/issues/88","updatedAt":"$RECENT"}]
JSON
output="$(bash "$WATCHDOG" 2>&1)" || true
if grep -q "Rate-limited: GitHub issue #88" <<< "$output" \
  && grep -q "^rate_limited=1$" "$GITHUB_OUTPUT"; then
  pass "Rate limit hit for recent existing issue"
else
  fail "Rate limit not applied. Output: $output"
fi
mutated=0
grep -qE "issue (create|comment|edit)" "$W/state/gh.log" && mutated=1 || true
if [ -f "$W/state/curl.log" ] && grep -q "POST" "$W/state/curl.log"; then
  mutated=1
fi
if [ "$mutated" = "1" ]; then
  fail "Rate-limited run still mutated issues: $(cat "$W/state/gh.log" "$W/state/curl.log" 2>/dev/null)"
else
  pass "Rate-limited run made no issue mutations"
fi

# --- Test 5: Watchdog handles missing PAPERCLIP_SERVICE_TOKEN ---
echo "==> Test: Watchdog handles missing PAPERCLIP_SERVICE_TOKEN gracefully"
fresh_state
export PAPERCLIP_SERVICE_TOKEN=""
output="$(bash "$WATCHDOG" 2>&1)" || true
if grep -q "PAPERCLIP_SERVICE_TOKEN not set" <<< "$output"; then
  pass "Watchdog warns about missing PAPERCLIP_SERVICE_TOKEN"
else
  fail "Watchdog did not warn about missing token. Output: $output"
fi
if grep -q "^paperclip_issue_url=$" "$GITHUB_OUTPUT"; then
  pass "Paperclip issue URL is empty when token missing"
else
  fail "Paperclip issue URL not empty when token missing"
fi
export PAPERCLIP_SERVICE_TOKEN="mock-paperclip-token"

# --- Test 6: Notify script ---
echo "==> Test: pr-ci-watchdog-notify.sh validation + execution"
notify_output="$(bash "$NOTIFY" 2>&1)" || true
if grep -q "Usage:" <<< "$notify_output"; then
  pass "Notify script shows usage on missing args"
else
  fail "Notify script missing usage message. Output: $notify_output"
fi
for state in success failure blocked; do
  if bash "$NOTIFY" "$state" "Test summary" "https://github.com/test/repo/issues/42" >/dev/null 2>&1; then
    pass "Notify script executes with $state"
  else
    fail "Notify script execution failed for $state"
  fi
done

# --- Summary ---
echo ""
if [ "$FAILURES" -gt 0 ]; then
  echo "==> $FAILURES check(s) failed"
  exit 1
fi
echo "==> all checks passed"
