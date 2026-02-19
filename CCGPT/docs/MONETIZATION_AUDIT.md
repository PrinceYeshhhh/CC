# Monetization Audit Checklist

Before launch, confirm all items. Revenue protection only – no feature creep.

## Usage tracked correctly

- [ ] **Chat count per month** – `Subscription.queries_this_period` incremented on each successful RAG query via `increment_usage()`.
- [ ] **Billing cycle** – `period_start` / `period_end` set from Stripe; usage reset on `invoice.payment_succeeded` and new period.
- [ ] **Token usage** – `ChatMessage.tokens_used` populated when available; admin cost dashboard sums it.

## Limits enforced server-side

- [ ] **Chat limit** – Enforced in `check_quota()` using `tier_config.get_tier_limits(tier)["chats_per_month"]`. No trust of frontend.
- [ ] **Document limit** – Enforced in documents upload using `PlanLimits.check_document_limit(plan_tier, doc_count)`; returns 402 with `error: "limit_exceeded"`.
- [ ] **Rate limiting** – Applied in RAG and middleware; 429 when exceeded.
- [ ] **Structured response** – All limit rejections return `{"error": "limit_exceeded", "message": "Upgrade your plan to continue.", "quota_info": {...}}`.

## Subscription tiers working

- [ ] **Tier config** – Single source in `app.core.tier_config`: Starter (1 file, 200 chats), Pro (5 files, 2000 chats), Agency (higher). All enforcement uses `get_tier_limits(tier)`.
- [ ] **PlanLimits** – `get_limits(plan_tier)` returns `queries_limit`, `documents_limit`, `storage_limit` from tier config for billing UI.

## No unlimited chat loophole

- [ ] **Free / no subscription** – `check_quota` raises 402 unless trial or active/trialing subscription (or past_due within grace).
- [ ] **Trial** – Allowed only when trial not expired; after expiry, 402.
- [ ] **Unlimited tiers** – Only Enterprise/White-label have `chats_per_month: -1`; all others have numeric caps.

## Abuse prevention working

- [ ] **Max question length** – RAG schema `query` max_length=4000; Pydantic rejects larger.
- [ ] **top_k cap** – RAG schema `top_k` le=5; no 20-chunk retrieval.
- [ ] **Context cap** – RAG service truncates context to 12k chars before LLM.
- [ ] **Max output tokens** – Gemini `GenerationConfig(max_output_tokens=1024)` (or `GEMINI_MAX_OUTPUT_TOKENS`).
- [ ] **Rate limiting** – Per-workspace/minute limits; 429 on exceed.
- [ ] **Direct API** – Same limits apply; no bypass by calling API without frontend.

## Billing state synced

- [ ] **Webhook** – Stripe `customer.subscription.updated` / `deleted` / `invoice.payment_failed` update `Subscription.status` and tier.
- [ ] **Downgrade** – On subscription.updated, tier and `monthly_query_quota` synced from Stripe; no premium access after downgrade.
- [ ] **Grace period** – `past_due` allowed for 3 days (`PAST_DUE_GRACE_DAYS`), then 402.

## Cost awareness active

- [ ] **Admin endpoint** – `GET /api/v1/admin/cost-metrics` (superuser) returns estimated Gemini cost (month/today), revenue estimate, margin.
- [ ] **Metrics** – Tokens summed from `ChatMessage.tokens_used`; rough $/1k applied for estimate.

## How to verify

1. Run abuse test: `python scripts/monetization_abuse_test.py --base-url <BACKEND>`.
2. Run revenue vs cost: `python scripts/revenue_vs_cost_simulation.py`.
3. Manually: create subscription, exhaust chat limit, expect 402 with `limit_exceeded`; upload past document limit, expect 402; call RAG with 5000-char query, expect 422.
4. Check admin cost-metrics: `GET /api/v1/admin/cost-metrics` with superuser token.

If all items are checked and tests pass, the system is monetization-safe for launch.
