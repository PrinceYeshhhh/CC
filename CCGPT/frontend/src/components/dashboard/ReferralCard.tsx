/**
 * Referral card: share link, referral count, bonus (1 free month per referral)
 */

import React, { useEffect, useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Gift, Copy, Users } from 'lucide-react';
import { api } from '@/lib/api';
import toast from 'react-hot-toast';

export function ReferralCard() {
  const [code, setCode] = useState<string | null>(null);
  const [shareUrl, setShareUrl] = useState<string>('');
  const [count, setCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [codeRes, listRes] = await Promise.all([
          api.get('/referrals/code').catch(() => ({ data: {} })),
          api.get('/referrals/').catch(() => ({ data: { referral_count: 0 } })),
        ]);
        setCode(codeRes.data?.referral_code ?? null);
        setShareUrl(codeRes.data?.share_url ?? '');
        setCount(listRes.data?.referral_count ?? 0);
      } catch (e) {
        console.error('Failed to fetch referral data', e);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  const copyLink = () => {
    if (shareUrl) {
      navigator.clipboard.writeText(shareUrl);
      toast.success('Referral link copied!');
    }
  };

  if (loading || !code) return null;

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Gift className="h-4 w-4" />
          Refer friends, get 1 free month
        </CardTitle>
        <CardDescription>Share your link. When they sign up, you get 1 free month.</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-2">
          <code className="text-xs bg-muted px-2 py-1 rounded flex-1 truncate">{shareUrl}</code>
          <Button size="sm" variant="outline" onClick={copyLink}>
            <Copy className="h-4 w-4" />
          </Button>
        </div>
        <div className="mt-2 flex items-center gap-1 text-sm text-muted-foreground">
          <Users className="h-4 w-4" />
          {count} referral{count !== 1 ? 's' : ''}
        </div>
      </CardContent>
    </Card>
  );
}
