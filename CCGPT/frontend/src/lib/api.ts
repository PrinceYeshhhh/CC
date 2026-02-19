import axios from 'axios';
import toast from 'react-hot-toast';
import { logApiDuration } from '@/lib/perf-logger';

// Dedupe network error toasts (avoid flood when many requests fail)
let lastNetworkErrorToast = 0;
const NETWORK_TOAST_DEBOUNCE_MS = 5000;

// Base URL: env or default. Prefer relative proxy in Vite dev to avoid CORS.
const isDev = typeof window !== 'undefined' && window.location && window.location.port === '5173';
// Single request + single response interceptor below; no duplicate registrations.
// Robust Vitest detection to avoid interceptors/timers in tests
const isTest = Boolean(
  (typeof process !== 'undefined' && process.env && (process.env.VITEST || process.env.NODE_ENV === 'test')) ||
  (typeof import.meta !== 'undefined' && (import.meta as any).env && (((import.meta as any).env.MODE === 'test') || (import.meta as any).env.VITEST)) ||
  (typeof globalThis !== 'undefined' && (globalThis as any).__vitest_browser__)
);
let API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || '/api/v1') as string;
if (isDev) {
  API_BASE_URL = '/api/v1';
}

if (!isTest && import.meta.env.DEV) {
  console.log('API Configuration:', {
    isDev,
    VITE_API_BASE_URL: import.meta.env.VITE_API_BASE_URL,
    VITE_API_URL: import.meta.env.VITE_API_URL,
    API_BASE_URL
  });
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
    'X-Requested-With': 'XMLHttpRequest',
  },
});

// Request interceptor with enhanced security
if (!isTest) {
  api.interceptors.request.use(
    (config) => {
      if (import.meta.env.DEV && import.meta.env.VITE_PERF_LOG === 'true') {
        (config as any)._perfStart = Date.now();
      }
      // Add CSRF token if available
      const csrfToken = localStorage.getItem('csrf_token');
      if (csrfToken) {
        config.headers = config.headers ?? {};
        config.headers['X-CSRF-Token'] = csrfToken;
      }
      
      // Add auth token
      const token = localStorage.getItem('auth_token');
      if (token) {
        config.headers = config.headers ?? {};
        config.headers.Authorization = `Bearer ${token}`;
      }
      
      // Add client version for security tracking
      config.headers = config.headers ?? {};
      config.headers['X-Client-Version'] = '1.0.0';
      
      return config;
    },
    (error) => {
      return Promise.reject(error);
    }
  );
}

// Response interceptor with enhanced error handling
if (!isTest) {
  api.interceptors.response.use(
    (response) => {
      const start = (response.config as any)._perfStart;
      if (typeof start === 'number' && import.meta.env.VITE_PERF_LOG === 'true') {
        logApiDuration(response.config.method ?? 'get', response.config.url ?? '', Date.now() - start);
      }
      // Store CSRF token if provided
      const csrfToken = response.headers['x-csrf-token'];
      if (csrfToken) {
        localStorage.setItem('csrf_token', csrfToken);
      }
      return response;
    },
    (error) => {
      const start = (error?.config as any)?._perfStart;
      if (typeof start === 'number' && import.meta.env.VITE_PERF_LOG === 'true') {
        logApiDuration(error.config?.method ?? 'get', error.config?.url ?? '', Date.now() - start);
      }
      // Offline handling
      try {
        if (typeof navigator !== 'undefined' && navigator && (navigator as any).onLine === false) {
          toast.error('You appear to be offline. Please check your connection.');
          return Promise.reject(error);
        }
      } catch {}

      // Lightweight retry for idempotent GETs and transient server errors (5xx, 429)
      // In dev: no retries on network errors (backend down) to fail fast
      const config = error.config || {};
      const method = (config.method || '').toLowerCase();
      const shouldRetry = method === 'get' || method === 'head';
      const status = error?.response?.status;
      const isNetworkError = !error?.response;
      const transient = !status || (status >= 500 && status < 600) || status === 429;
      const maxRetries = isDev && isNetworkError ? 0 : 3;
      (config as any).__retryCount = (config as any).__retryCount || 0;
      if (shouldRetry && transient && (config as any).__retryCount < maxRetries) {
        (config as any).__retryCount += 1;
        const backoff = Math.min(1000 * Math.pow(2, (config as any).__retryCount - 1), 4000);
        return new Promise((resolve) => setTimeout(resolve, backoff)).then(() => api(config));
      }

      // Handle different types of errors
      if (error.response) {
        const status = error.response.status;
        const data = error.response.data;
        
        // Handle authentication errors
        if (status === 401) {
          // Clear stored tokens
          localStorage.removeItem('auth_token');
          localStorage.removeItem('csrf_token');
          localStorage.removeItem('refresh_token');
          
          // Redirect to login if not already there
          if (window.location.pathname !== '/login') {
            window.location.href = '/login';
          }
          
          // On login page, show actual error (e.g. Invalid credentials); elsewhere show session expired
          const msg = window.location.pathname === '/login'
            ? (data?.detail || 'Invalid credentials')
            : 'Session expired. Please log in again.';
          toast.error(msg);
          return Promise.reject(error);
        }
        
        // Handle rate limiting
        if (status === 429) {
          const retryAfter = error.response.headers['retry-after'];
          toast.error(`Rate limit exceeded. Please try again in ${retryAfter || 'a few'} seconds.`);
          return Promise.reject(error);
        }
        
        // Handle account lockout
        if (status === 423) {
          toast.error('Account temporarily locked due to multiple failed attempts.');
          return Promise.reject(error);
        }
        
        // Handle quota exceeded
        if (status === 402) {
          toast.error('Quota exceeded. Please upgrade your plan.');
          return Promise.reject(error);
        }
        
        // Show user-friendly error messages (handle FastAPI detail as string or array)
        let message: string = 'Request failed';
        const detail = data?.detail;
        if (typeof detail === 'string') {
          message = detail;
        } else if (Array.isArray(detail) && detail.length > 0) {
          const first = detail[0];
          message = typeof first === 'object' && first?.msg ? first.msg : String(first);
        } else if (data?.message) {
          message = data.message;
        } else if (error.message) {
          message = error.message;
        }
        toast.error(message);
      } else if (error.request) {
        // Network error - show once per 5s to avoid toast flood
        const method = (error.config?.method || '').toLowerCase();
        const now = Date.now();
        if ((!isDev || method !== 'get') && now - lastNetworkErrorToast > NETWORK_TOAST_DEBOUNCE_MS) {
          lastNetworkErrorToast = now;
          toast.error('Backend unreachable. Ensure it is running on port 8000.');
        }
      } else {
        // Other error
        toast.error('An unexpected error occurred.');
      }
      
      return Promise.reject(error);
    }
  );
}

export function setAuthToken(token: string | null) {
  if (token) {
    localStorage.setItem('auth_token', token);
  } else {
    localStorage.removeItem('auth_token');
  }
}

export function getAuthToken(): string | null {
  return localStorage.getItem('auth_token');
}


