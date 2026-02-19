# Phase 9: Monetization Lock-In – Deliverable Summary

## 1. Tier structure implemented

- **Central config** – `app/core/tier_config.py`: single source of truth for all limits.
  - **Starter**: 1 file, 200 chats/month, 50k token budget, basic analytics.
  - **Pro**: 5 files, 2000 chats/month, 200k token budget, advanced analytics.
  - **Agency**: 50 files, 20k chats/month, 1M token budget, advanced analytics.
  - **Enterprise / White-label**: unlimited chats/documents (configurable).
- **PlanLimits** – `app/utils/plan_limits.py` now uses `get_tier_limits(tier)` for all checks and returns `queries_limit`, `documents_limit`, `storage_limit` for billing UI compatibility.

## 2. Usage tracking

- **Existing model** – `Subscription.queries_this_period`, `period_start`, `period_end`; reset on Stripe `invoice.payment_succeeded` and period roll.
- **Chat usage** – Incremented via `increment_usage()` after each successful RAG query.
- **Token usage** – Stored on `ChatMessage.tokens_used`; admin cost dashboard sums for cost estimate.

## 3. Limit enforcement summary

| Check | Where | Response |
|-------|--------|----------|
| Chat/month | `check_quota()` using `tier_config.chats_per_month` | 402 `limit_exceeded` |
| Document count | Documents upload + `PlanLimits.check_document_limit()` | 402 `limit_exceeded` |
| Subscription active | `check_quota()` lifecycle (active/trialing/past_due grace/canceled) | 402 when inactive or grace expired |
| Rate limit | RAG + middleware | 429 |
| Token budget | RAG token_budget_service | 429 |
| Max query length | RAG schema `max_length=4000` | 422 |
| top_k | RAG schema `le=5` | Validated |
| Context length | RAG service truncate at 12k chars | Capped |
| Max output tokens | Gemini `GenerationConfig(max_output_tokens=1024)` | Capped |

All 402 limit responses return:
```json
{
  "error": "limit_exceeded",
  "message": "Upgrade your plan to continue.",
  "quota_info": { ... }
}
```

## 4. Subscription lifecycle

- **Active / Trialing** – Full access.
- **Past due** – Allowed for `PAST_DUE_GRACE_DAYS` (3), then 402.
- **Canceled / Unpaid** – 402; no chat access.
- **Webhook** – `customer.subscription.updated` / `deleted` / `invoice.payment_failed` update status and tier; downgrade syncs tier so premium access is removed.

## 5. LLM cost protection

- Max question length 4000 chars (RAG schema).
- top_k capped at 5.
- Context truncated to 12k chars before Gemini.
- Max output tokens 1024 (config: `GEMINI_MAX_OUTPUT_TOKENS`).

## 6. Admin cost dashboard

- **GET /api/v1/admin/cost-metrics** (superuser): estimated Gemini cost (month/today), chats this month, average cost per chat, revenue estimate (by tier), margin estimate.

## 7. Abuse test and revenue simulation

- **scripts/monetization_abuse_test.py** – Rapid RAG requests, direct upload, oversized query; expects rate limit or 402.
- **scripts/revenue_vs_cost_simulation.py** – 5 Starter, 3 Pro, 1 Agency; computes revenue vs estimated cost; confirms revenue > cost with current limits.

## 8. Monetization audit

- **docs/MONETIZATION_AUDIT.md** – Checklist: usage tracked, limits enforced server-side, tiers working, no unlimited loophole, abuse prevention, billing synced, cost awareness.

## Confirmation

- Usage is tracked; limits are enforced from a single tier config; subscription lifecycle and grace are handled; billing webhook keeps tier/status in sync; cost dashboard and scripts are in place; audit checklist is documented. System is monetization-safe for launch.
