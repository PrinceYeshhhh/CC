import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';

export interface DashboardBillingInfo {
  plan: string;
  status: string;
  is_trial?: boolean;
  trial_end?: string;
  current_period_end?: string;
  cancel_at_period_end?: boolean;
  usage?: {
    queries_used?: number;
    queries_limit?: number;
    documents_used?: number;
    documents_limit?: number;
    storage_used?: number;
    storage_limit?: number;
  };
  billing_portal_url?: string;
  [key: string]: unknown;
}

interface DashboardBillingContextType {
  billingInfo: DashboardBillingInfo | null;
  loading: boolean;
  error: string | null;
  refetchBillingStatus: () => Promise<void>;
  setBillingInfo: (info: DashboardBillingInfo | null) => void;
}

const DashboardBillingContext = createContext<DashboardBillingContextType | undefined>(undefined);

export function DashboardBillingProvider({ children }: { children: React.ReactNode }) {
  const [billingInfo, setBillingInfoState] = useState<DashboardBillingInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refetchBillingStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get('/billing/status');
      setBillingInfoState(res.data ?? null);
    } catch (e) {
      console.error('Failed to fetch billing status:', e);
      setError('Failed to load billing status');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refetchBillingStatus();
  }, [refetchBillingStatus]);

  const setBillingInfo = useCallback((info: DashboardBillingInfo | null) => {
    setBillingInfoState(info);
  }, []);

  const value = useMemo(
    () => ({
      billingInfo,
      loading,
      error,
      refetchBillingStatus,
      setBillingInfo,
    }),
    [billingInfo, loading, error, refetchBillingStatus, setBillingInfo]
  );

  return (
    <DashboardBillingContext.Provider value={value}>
      {children}
    </DashboardBillingContext.Provider>
  );
}

export function useDashboardBilling() {
  const ctx = useContext(DashboardBillingContext);
  if (ctx === undefined) {
    throw new Error('useDashboardBilling must be used within DashboardBillingProvider');
  }
  return ctx;
}

/** Derive hasAccess from billing info (single source of truth). Fail open on error. */
export function useDashboardAccess() {
  const { billingInfo, loading, error } = useDashboardBilling();
  const hasAccess = useMemo(() => {
    if (error) return true; // fail open if billing check failed
    if (!billingInfo) return false;
    const { plan, status } = billingInfo;
    return (
      (plan === 'free_trial' && status === 'trialing') ||
      (plan === 'starter' && status === 'active') ||
      (plan === 'pro' && status === 'active') ||
      (plan === 'enterprise' && status === 'active') ||
      (plan === 'white_label' && status === 'active')
    );
  }, [billingInfo, error]);
  return { billingInfo, loading, hasAccess };
}
