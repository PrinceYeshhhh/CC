# Frontend performance

## Evaluate in production (not dev)

Dev mode is intentionally slower (HMR, source maps, no minification). Always measure with a **production build**.

### Build and preview

```bash
npm run build
npm run preview
```

Then open the URL shown (e.g. `http://localhost:5173`) and measure in the browser.

### What to measure

- **Page load:** Time to first contentful paint (FCP) and largest contentful paint (LCP). Use DevTools → Lighthouse or Performance.
- **Navigation:** Time from click to new route visible. Target &lt;1s.
- **Chat / API:** Time from user action to first meaningful response (e.g. chat reply, dashboard data).
- **No duplicate calls:** In Network tab, confirm each user action triggers only the expected API requests (no repeated `/billing/status`, auth refresh loops, etc.).

### Quick Lighthouse (production)

1. `npm run build && npm run preview`
2. Open Chrome DevTools → Lighthouse.
3. Select “Performance”, device “Desktop” or “Mobile”.
4. Run and review FCP, LCP, TBT.

---

## Before vs after: performance logs (Step 9, dev only)

To compare before/after optimizations:

1. Create or edit **`.env.local`** in the frontend directory:
   ```bash
   VITE_PERF_LOG=true
   ```
2. Run **`npm run dev`** and open the app in the browser.
3. Open DevTools → **Console**. You will see:
   - **API duration:** `[perf] API get /analytics/overview 120ms` for each request.
   - **Render count:** `[perf] render #1 Overview` (and #2, #3, then every 10th) for Overview and Billing.
   - **Navigation:** `[perf] nav /dashboard → /dashboard/billing 45ms` when you change routes.

**Compare:** Run the same flows before and after optimizations; check that API counts and durations are as expected and render counts stay low.

---

## Validation checklist (Step 10)

Run these manually after all optimizations. Use **production build** for final check: `npm run build && npm run preview`.

### How to run

1. Open the app (dev or preview).
2. Open DevTools → **Network** (to confirm no duplicate calls).
3. Go through each item below; confirm no freezing, &lt;1s navigation, instant buttons.

### Checklist

| Flow | What to confirm |
|------|------------------|
| **Login** | Submit credentials → no freeze → redirect in &lt;1s; no repeated auth requests. |
| **Dashboard navigation** | Click Sidebar: Overview, Billing, Analytics, etc. Each route switch &lt;1s; no blank flash; skeleton or content appears. |
| **File upload (Documents)** | Go to Documents → drag/drop or choose file → button responds; list updates; no full-page block. |
| **Chat (Widget Preview)** | Embed page → open Widget Preview → send 2–3 messages. Messages append; scroll to bottom; no flicker. |
| **Billing page** | Go to Billing → page shell appears; sections fill in (skeletons then data). Click **Refresh** → Network shows 4 requests (1× status + 3× plans/payment/invoices), not 5+. |
| **Embed** | Go to Embed → open page → one fetch for codes. Click Refresh → one request. No duplicate fetch on open. |

### Success criteria

- **No freezing** during any action.
- **Navigation &lt;1 second** between dashboard routes.
- **Buttons respond instantly** (no perceived delay).
- **No layout shift chaos** (skeletons match final layout).
- **No flickering re-renders** (stable lists and forms).
