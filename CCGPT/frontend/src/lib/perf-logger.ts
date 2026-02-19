/**
 * Dev-only performance logging for before/after optimization comparison.
 * No-op in production. Enable via VITE_PERF_LOG=true or import.meta.env.DEV.
 */

const enabled =
  typeof import.meta !== 'undefined' &&
  import.meta.env.DEV &&
  (import.meta.env.VITE_PERF_LOG === 'true' || import.meta.env.VITE_PERF_LOG === '1');

function shouldLog(): boolean {
  return enabled;
}

let renderCounts: Record<string, number> = {};

/** Call at top of a component to log its render count (dev only). Set VITE_PERF_LOG=true to enable. */
export function logRenderCount(componentName: string): void {
  if (typeof window === 'undefined' || !shouldLog()) return;
  renderCounts[componentName] = (renderCounts[componentName] ?? 0) + 1;
  if (renderCounts[componentName] <= 3 || renderCounts[componentName] % 10 === 0) {
    console.log(`[perf] render #${renderCounts[componentName]} ${componentName}`);
  }
}

/** Reset render counts (e.g. before a new test run). */
export function resetRenderCounts(): void {
  renderCounts = {};
}

/** Log API request duration (call from response interceptor or after fetch). */
export function logApiDuration(method: string, url: string, durationMs: number): void {
  if (!shouldLog()) return;
  const shortUrl = url.replace(/\?.*$/, '').replace(/^.*\/api\/v1/, '');
  console.log(`[perf] API ${method} ${shortUrl} ${durationMs.toFixed(0)}ms`);
}

/** Log navigation timing (call when route changes). */
export function logNavigation(from: string, to: string, durationMs: number): void {
  if (!shouldLog()) return;
  console.log(`[perf] nav ${from} → ${to} ${durationMs.toFixed(0)}ms`);
}
