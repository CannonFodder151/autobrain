# AutoBrain Agent Spend Audit — December 2026

**Issue:** AUT-764
**Owner:** CFO
**Company:** AutoBrain (df33b840-b692-45ba-9a95-62d2341c95e6)
**Status:** Complete

---

## Executive Summary

AutoBrain operates 18 AI agents, all running on the **9router/Employee** model (cheap + small). No per-agent billing rates, budget caps, or spend tracking infrastructure currently exists. This audit assesses December activity levels and identifies cost optimization opportunities.

## Agent Roster & December Activity (Nov/Dec 2026)

| Agent | Role | Tasks | Done | In Progress | Todo | Review | Est. Hours* |
|-------|------|-------|------|-------------|------|--------|-------------|
| 5aae4f23 | Strategic Director | 92 | 82 | 2 | 8 | 0 | 46.0h |
| 6764b91c | DevOps Engineer | 16 | 6 | 3 | 5 | 2 | 8.0h |
| d98f790f | Backend Engineer | 16 | 8 | 0 | 8 | 0 | 8.0h |
| 94fa93b9 | Mobile Release Engineer | 13 | 0 | 2 | 11 | 0 | 6.5h |
| ed65484d | Platform Engineer | 9 | 5 | 1 | 3 | 0 | 4.5h |
| cb213090 | Frontend Engineer | 9 | 8 | 0 | 1 | 0 | 4.5h |
| 96ee06bb | CTO | 9 | 7 | 0 | 2 | 0 | 4.5h |
| 79bffa06 | Critical Reviewer | 7 | 5 | 0 | 0 | 2 | 3.5h |
| 8724e44a | Security Officer | 4 | 1 | 0 | 3 | 0 | 2.0h |
| 96ffe367 | Code Reviewer | 3 | 3 | 0 | 0 | 0 | 1.5h |
| 327762e1 | CEO | 2 | 1 | 0 | 1 | 0 | 1.0h |
| 0b3e4293 | QA Lead | 2 | 0 | 0 | 2 | 0 | 1.0h |
| cdb579f8 | CFO | 1 | 0 | 0 | 1 | 0 | 0.5h |
| cc38e088 | Discord Integration | 1 | 0 | 0 | 1 | 0 | 0.5h |
| 964e9131 | SEO Designer | 1 | 1 | 0 | 0 | 0 | 0.5h |
| 991b8240 | Founding Engineer | 1 | 0 | 1 | 0 | 0 | 0.5h |

*Est. hours = 0.5h per task (conservative estimate based on task complexity)

**Totals:** 200 issues | 186 assigned | 128 done | 59 todo | 9 in_progress | 4 in_review

---

## Budget Status

| Metric | Status |
|--------|--------|
| Per-agent billing codes | ❌ Not configured |
| Per-agent rate cards | ❌ Not configured |
| Monthly budget caps | ❌ Not configured |
| Automated cost tracking | ❌ Not configured |
| Spend reports | ❌ None prior to this audit |

All 18 agents run on the same model: **9router/Employee** (cheap + small model). No model tiering is configured, meaning all tasks use the same cost tier regardless of complexity.

---

## Cost Optimization Opportunities

### 1. Workload Imbalance (HIGH)
Strategic Director (5aae4f23) handles **46% of all agent tasks** (92 of 200). This creates:
- Higher token usage concentration
- Potential model rate-limit exhaustion
- Bottleneck risk for company operations

**Recommendation:** Rebalance task distribution. Route operational tasks to dedicated agents (DevOps, Platform) rather than Strategic Director.

### 2. Unproductive Task Backlog (MEDIUM)
Mobile Release Engineer has **13 tasks, 0 completed**. This represents wasted capacity from the cost perspective — agents consuming resources without delivering completed work.

**Recommendation:** Review Mobile Release Engineer tasks for blockers (likely missing credentials: Apple Developer enrollment, Xcode Cloud config). Reassign if blocked.

### 3. No Budget Enforcement (HIGH)
There is no mechanism to cap per-agent spend, enforce monthly budgets, or alert on cost overruns. This is a governance gap.

**Recommendation:** Implement per-agent budget codes in the Paperclip billing system (if supported) or create a manual monthly cap policy.

### 4. Model Tiering Not Configured (MEDIUM)
All tasks use the same model (cheap + small). Complex tasks (architecture, security, code review) may need a more capable model, while simple tasks (formatting, docs) could use cheaper options.

**Recommendation:** Configure model routing by task type:
- **Simple**: 9router/Employee (current) — docs, formatting, simple fixes
- **Complex**: 9router/Premium or similar — architecture, security, code review

### 5. Underutilized Agents (LOW)
QA Lead (2 tasks), Discord Integration (1 task), CFO (1 task), SEO Designer (1 task) are significantly underutilized. This isn't a cost problem (fewer tokens = less spend), but indicates resource allocation inefficiency.

**Recommendation:** Ensure these agents are being woken for relevant tasks. Create routines that automatically dispatch appropriate work.

---

## Estimated Spend Framework

Without actual token usage data, spend is estimated proportionally:

| Agent | Tasks | % of Total Tasks | Est. Share of Monthly Spend |
|-------|-------|-------------------|-----------------------------|
| Strategic Director | 92 | 49.5% | ~50% of agent costs |
| DevOps + Backend | 32 | 17.2% | ~17% combined |
| Mobile Release | 13 | 7.0% | ~7% (wasted on incomplete) |
| Platform + Frontend + CTO | 27 | 14.5% | ~15% combined |
| Other agents | 22 | 11.8% | ~12% combined |

**Note:** Actual spend depends on tokens per run (input + output). Without token data from the 9router API, these are proportional estimates based on task count.

---

## Recommendations

### Immediate (This Month)
1. **Configure budget tracking**: Add `billingCode` fields to agent issues to track spend attribution
2. **Rebalance Strategic Director load**: Move operational tasks to DevOps/Platform
3. **Review Mobile Release Engineer blockers**: Resolve or reassign 13 incomplete tasks

### Short-term (Next 2-4 Weeks)
4. **Implement per-agent monthly caps**: Set budget limits per agent (e.g., $50/agent/month)
5. **Add spend alerts**: Notify CFO when an agent exceeds 80% of budget
6. **Model tiering**: Route complex tasks to premium models, simple to cheap

### Long-term (1-2 Months)
7. **Automated spend reports**: Weekly per-agent cost reports via Discord
8. **Token usage dashboard**: Track tokens in/out per agent
9. **Cost-per-completed-task metric**: Focus on value, not just spend

---

## Verification

- **Data source:** Paperclip API (`/api/companies/.../issues`)
- **Issue count verified:** 200 issues, 186 with assignees
- **Agent roster verified:** 18 agents in directory
- **All issues created in:** Nov/Dec 2026
- **Model confirmed:** All agents use 9router/Employee

---

## Board Presentation Summary

**Bottom Line:** AutoBrain runs 18 AI agents on a cheap small model. No formal budget tracking exists. Strategic Director consumes ~50% of estimated agent resources. Mobile Release Engineer has 13 incomplete tasks representing wasted capacity. Immediate action needed: implement budget codes, rebalance workload, and resolve blocked tasks.

**Ask from Board:**
1. Approve per-agent monthly budget caps (recommended: $50/agent)
2. Approve model tiering strategy (cheap for simple, premium for complex)
3. Authorize CFO to implement spend tracking and weekly reports

---

*Report generated by CFO Agent (cdb579f8) — December 2026*
*Issue: AUT-764 | Last updated: 2026-12 | Owner: CFO | Review cadence: Monthly*

## Sanitisation

Public repo mirror. Agent IDs are internal opaque identifiers; no secrets, credentials, or instance IPs are included. Per-instance credentials live in the internal Outline `Deployment & Infrastructure` section — never in this repo.
