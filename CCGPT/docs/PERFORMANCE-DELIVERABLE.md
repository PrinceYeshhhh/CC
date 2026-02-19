# Frontend performance stabilization — final deliverable

This document summarizes the performance cleanup phase (Steps 1–10). No UI redesign or new features were added.

---

## 1. Re-render loops fixed

| Location | Issue | Fix |
|----------|--------|-----|
| **Overview** | `fetchData` recreated every render; passed to effect | Wrapped in `useCallback` with `[]`; effect deps `[fetchData]`. |
| **Analytics** | `loadAnalytics` recreated every render | Wrapped in `useCallback` with `[timeRange]`; effect deps `[loadAnalytics]`. |
| **Performance** | `fetchData` / `handleRefresh` recreated | Both wrapped in `useCallback` with correct deps. |
| **Billing** | `fetchBillingData` recreated | Wrapped in `useCallback` with `[]`. |
| **Embed** | `fetchCodes` recreated | Wrapped in `useCallback` with `[]`. |
| **Settings** | `fetchSettings` defined after effect | Moved to `useCallback` and effect deps `[fetchSettings]`. |
| **Pricing** | `fetchPricingPlans` after effect | Wrapped in `useCallback`; effect deps `[fetchPricingPlans]`. |
| **Features** | `checkSubscriptionStatus` unstable in effect | Wrapped in `useCallback`; effect deps `[isAuthenticated, checkSubscriptionStatus]`. |
| **Sidebar** | `fetchBillingInfo` in effect | Wrapped in `useCallback`; effect deps `[fetchBillingInfo]`. |
| **WidgetBehaviorControl** | `checkSubscriptionStatus` in effect | Wrapped in `useCallback` with `[workspaceId]`; effect deps `[checkSubscriptionStatus]`. |
| **WhiteLabelPopup** | `fetchWhiteLabelPricing` in effect | Wrapped in `useCallback`; effect deps `[isOpen, fetchWhiteLabelPricing]`. |
| **DashboardAccessControl** | `checkAccess` in effect | Wrapped in `useCallback`; effect deps `[checkAccess]`. |
| **AuthContext** | `refreshUser` called itself after token refresh (recursion risk) | Single retry with `isRetryAfterRefresh` flag; no repeated refresh calls. |
| **usePerformance** | Response interceptor never ejected | Store interceptor id in ref; eject in cleanup to avoid duplicate/leftover interceptors. |

---

## 2. Duplicate API calls removed

| Before | After |
|--------|--------|
| **`/billing/status`** called by DashboardAccessControl, Sidebar, Overview, and Billing on dashboard load (3–4×) | **Single source:** `DashboardBillingProvider` fetches once on dashboard mount. Sidebar, DashboardAccessControl, Overview, and Billing consume from context. |
| Billing page: 4 parallel calls on mount + Sidebar already had 1 | Billing page: 0× billing/status on mount (from context); only plans, payment methods, invoices (3 calls). Refresh = 1× refetch status + 3× rest. |

**Summary:** One `/billing/status` per dashboard session (or per explicit Refresh on Billing).

---

## 3. Contexts refactored

| Change | Purpose |
|--------|---------|
| **WorkspaceProvider** | Moved from wrapping entire app to **dashboard route only** (`/dashboard`). Public routes no longer under WorkspaceProvider; fewer re-renders and no workspace fetch on home/pricing/etc. |
| **DashboardBillingProvider** | **New**, dashboard-scoped only. Provides billing status once; used by Sidebar, DashboardAccessControl, Overview, Billing. No global billing state. |
| **AuthProvider** | Left global (required for all routes). |
| **ThemeProvider / QueryClientProvider** | Left global. |

---

## 4. Lazy loading implemented

- All route-level components are loaded with **`React.lazy()`**: Home, Features, Pricing, FAQ, Login, Register, UserProfile, **NotFound**, DashboardLayout, Overview, Documents, Embed, Analytics, Performance, Billing, Settings.
- **Single `Suspense`** with a shared **`RouteFallback`** (spinner + “Loading…”) wraps all routes.
- **Vite** code splitting is in place via dynamic `import()` and `manualChunks` (vendor, charts, ui, forms, utils) in `vite.config.ts`.

---

## 5. Blocking page loads fixed (Steps 1–2)

- **Overview:** Page renders immediately; stats, chart, top questions, billing/usage each have independent loading state and skeletons; fetches run in parallel and update independently.
- **Analytics:** Same pattern; metrics, query data, hourly, top questions, satisfaction load independently with per-section loading.
- **Billing:** Page shell and header render immediately; current plan, usage, plans, payment methods, invoices show skeletons then content; no full-page spinner.
- **Performance:** Header and tabs render immediately; overview cards show skeletons until data loads.
- **Embed:** Embed codes section shows skeleton while loading.

---

## 6. Chat (WidgetPreview) optimizations (Step 8)

- **Stale closure:** Bot message id and list update now use **functional updates** (`setMessages(prev => [...prev, newMessage])`) so IDs and list are correct.
- **Re-renders:** **`MessageBubble`** wrapped in **`React.memo`** so only new/changed messages re-render; list no longer re-renders every message.
- **Scroll:** **`messagesEndRef`** + **`scrollIntoView`** when `messages.length` or `isTyping` changes; smooth scroll to bottom without heavy DOM recalculation.
- **Handlers:** **`handleSendMessage`** and **`handleKeyPress`** wrapped in **`useCallback`** to avoid unnecessary child re-renders.

---

## 7. Network / API layer (Steps 7 & 9)

- **API client:** Single request and single response interceptor; no duplicate registration. Retries only for GET/HEAD, transient errors, max 3 with backoff. Console.log only in dev.
- **Auth refresh:** Single retry after token refresh; no recursion; `setAuthToken` called so `getAuthToken()` is up to date for the retry.
- **Perf logging (dev):** Optional `VITE_PERF_LOG=true` enables `[perf] API <method> <url> <ms>` in console. `logRenderCount(componentName)` and `logApiDuration` in `@/lib/perf-logger.ts` for before/after comparison.

---

## 8. Before vs after (how to compare)

1. **Production:** `npm run build && npm run preview` — measure FCP, LCP, navigation time (target &lt;1s), and Network tab for duplicate calls.
2. **Dev + logs:** Set `VITE_PERF_LOG=true` in `.env.local`, run `npm run dev` — compare API durations and (if added) render counts before/after changes.
3. **Lighthouse:** Run on production build; compare Performance score and metrics.

---

## 9. Step 9 — Measure before & after

- **perf-logger.ts:** `logRenderCount(componentName)`, `logApiDuration(method, url, ms)`, `logNavigation(from, to, ms)`, `resetRenderCounts()`. All no-op unless `VITE_PERF_LOG=true` in dev.
- **API client:** On each request, stores `_perfStart`; on each response (success or error), logs duration via `logApiDuration`. Only when `VITE_PERF_LOG=true`.
- **NavigationLogger:** Component mounted inside Router; logs `[perf] nav /path → /path2 45ms` on route change when perf logging enabled.
- **Heavy components:** Overview and Billing call `logRenderCount('Overview')` / `logRenderCount('Billing')` so render counts appear in console when perf log is on.

**Compare:** Enable `VITE_PERF_LOG=true`, run same flows before/after; check API durations, render counts, and nav timings.

---

## 10. Step 10 — Validate UX responsiveness

Full checklist and “How to run” are in **`PERF.md`** (Validation checklist section). Summary:

- **Login** — No freeze; redirect &lt;1s.
- **Dashboard navigation** — Each route switch &lt;1s; no blank flash.
- **File upload (Documents)** — Button responds; no full-page block.
- **Chat (Widget Preview)** — Messages append; scroll to bottom; no flicker.
- **Billing** — Skeletons then data; Refresh = 4 calls (1 status + 3 others), not 5+.
- **Embed** — Buttons respond; no duplicate fetch on open.

**Confirm:** No freezing; navigation &lt;1s; buttons instant; no layout shift; no flickering re-renders.

---

## 11. Files touched (summary)

- **App.tsx** — Lazy NotFound, RouteFallback, WorkspaceProvider scoped to dashboard.
- **DashboardLayout.tsx** — Wrapped in DashboardBillingProvider.
- **Overview, Analytics, Billing, Performance, Embed** — Non-blocking load, skeletons, useCallback/effect deps, and (where applicable) dashboard billing context.
- **Sidebar, DashboardAccessControl** — Use dashboard billing context; no local billing fetch.
- **Documents** — Already had useCallback; no change.
- **Settings, Pricing, Features, WhiteLabelPopup, WidgetBehaviorControl** — useCallback and effect deps.
- **AuthContext** — refreshUser single-retry; no recursion.
- **api.ts** — Dev-only config log; optional perf timing when VITE_PERF_LOG=true.
- **usePerformance.ts** — Eject response interceptor on cleanup.
- **WidgetPreview.tsx** — MessageBubble memo, functional state updates, scroll ref, useCallback.
- **DashboardBillingContext.tsx** — New dashboard-scoped billing context.
- **perf-logger.ts** — New dev-only perf logging.
- **PERF.md** — Build/preview, what to measure, perf logs, validation checklist.
- **PERFORMANCE-DELIVERABLE.md** — This document.

Focus was on responsiveness, removing render chaos, and eliminating duplicate or blocking behavior—no redesign and no over-optimization.
