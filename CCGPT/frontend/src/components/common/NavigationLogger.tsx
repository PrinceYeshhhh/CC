import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { logNavigation } from '@/lib/perf-logger';

/**
 * Dev-only: logs navigation timing when VITE_PERF_LOG=true.
 * Renders nothing. Mount inside Router.
 */
export function NavigationLogger() {
  const location = useLocation();
  const prevPathRef = useRef<string>(location.pathname);
  const navStartRef = useRef<number>(Date.now());

  useEffect(() => {
    const from = prevPathRef.current;
    const to = location.pathname;
    if (from !== to) {
      const durationMs = Date.now() - navStartRef.current;
      logNavigation(from, to, durationMs);
      prevPathRef.current = to;
    }
    navStartRef.current = Date.now();
  }, [location.pathname]);

  return null;
}
