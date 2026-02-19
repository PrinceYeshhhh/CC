import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

export function useOnboarding() {
  const [hasDocuments, setHasDocuments] = useState(false);
  const [hasEmbedCode, setHasEmbedCode] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const [docsRes, codesRes] = await Promise.all([
          api.get('/documents/').catch(() => ({ data: [] })),
          api.get('/embed/codes').catch(() => ({ data: [] })),
        ]);
        const docs = docsRes.data || [];
        const codes = codesRes.data || [];
        setHasDocuments(Array.isArray(docs) && docs.length > 0);
        setHasEmbedCode(Array.isArray(codes) && codes.length > 0);
      } catch {
        setHasDocuments(false);
        setHasEmbedCode(false);
      } finally {
        setLoading(false);
      }
    };
    fetchStatus();
  }, []);

  return { hasDocuments, hasEmbedCode, loading };
}
