# Go-to-Market System & Growth Engine

## Defined Niche

**Primary vertical:** Shopify D2C brands (direct-to-consumer e-commerce)

**Positioning:** "AI support infrastructure for small e-commerce businesses that converts visitors into customers."

- Niche-specific landing copy: `frontend/src/config/gtm.ts`
- Use-case onboarding: Documents → Embed (5 min)
- Demo FAQ examples for D2C: returns, shipping, sizing, order tracking

---

## Landing Page Messaging Structure

| Section | Purpose |
|---------|---------|
| Hero | Clear problem: "Stop Losing Sales to Support Delays" |
| How It Works | 3 steps: Upload FAQ → Copy embed code → Done |
| Problem + Value | Business language only; no AI buzzwords |
| Pricing CTA | Simple pricing; 5 min setup |
| Final CTA | "Ready to stop losing customers to slow support?" |

---

## Onboarding Flow (5 minutes)

```
Sign up → Upload FAQ → Copy embed code → Go live
```

1. **Sign up** — Registration (simplified; no credit card)
2. **Upload FAQ** — Documents page; drop PDF/doc
3. **Copy embed code** — Embed page; one snippet
4. **Go live** — Paste before `</body>` on site

Post-trial success redirects to `/dashboard/documents` (not Overview) to prioritize upload.

---

## Growth Loop

**Product-led growth flywheel:**

1. Customer installs widget on their site
2. Their visitors see "Powered by CustomerCareGPT" (free tier)
3. Other business owners click → land on signup
4. New signup → new widget → loop

**Implementation:**

- Free / free_trial: badge shown by default
- Paid (starter, pro, enterprise, white_label): badge hidden; optional toggle in Embed settings for paid users who want to support
- Badge: subtle footer link in widget input area

---

## Referral Mechanism

- **Offer:** 1 free month per referral
- **Flow:** User shares link with `?ref=CODE`; referred user signs up with that code
- **Tracking:** `referrals` table; `referral_code` on users
- **Dashboard:** Referral card shows count and share link
- **Bonus application:** Manual (founder applies 1 free month when referred user converts)

---

## Early Case Studies (post first 5 paying users)

Collect:

- Before vs after support time saved
- Customer satisfaction feedback
- Screenshot testimonials
- Add to landing page under "Trusted by D2C brands"

Placeholder: `LANDING_PAGE.caseStudiesPlaceholder` in gtm.ts

---

## Retention Email Concept

**Weekly usage summary:**

1. "Top 5 customer questions this week"
2. "Knowledge gaps detected" (questions the bot couldn't answer well)
3. Light insight: "Your widget answered X queries. Most popular: returns policy."

**Implementation:** Background job or Zapier → email service (SendGrid, etc.). Data from analytics endpoints.

---

## Founder KPI Dashboard (weekly)

| Metric | Source |
|--------|--------|
| New signups | Auth / analytics |
| Activated users | Documents count > 0 AND queries > 0 |
| Paying users | Billing status |
| MRR | Billing aggregation |
| Churn | Cancellations |
| Avg cost per user | Usage / infra cost |
| Gross margin | Revenue − cost |

**Implementation:** Admin endpoints (`/admin/...`) or internal dashboard. Track weekly, not daily.

---

## Pricing Strategy Validation

Test:

- **Option A:** $19 / $39 / $99 flat tiers
- **Option B:** Base + usage add-on
- **Option C:** Free + paid (current)

Monitor: conversion rate, upgrade rate, churn, cost per user. Adjust based on data.

---

## Expansion Strategy

After niche dominance (Shopify D2C):

1. **1 niche** — D2C brands
2. **100 users** — Validate
3. **Refine messaging** — Based on feedback
4. **Improve retention** — Weekly emails, knowledge gap detection
5. **Then expand** — Clinics, coaching, real estate, etc.

**Rule:** Dominance > generalization. Build focused momentum.
