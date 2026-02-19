/**
 * Onboarding checklist: Sign up → Upload FAQ → Copy embed code → Go live
 * Target: 5 minutes. No complex dashboard first.
 */

import React from 'react';
import { Link } from 'react-router-dom';
import { Card, CardContent } from '@/components/ui/card';
import { CheckCircle, Upload, Copy, Zap } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface OnboardingChecklistProps {
  hasDocuments: boolean;
  hasEmbedCode: boolean;
  onDismiss?: () => void;
}

export function OnboardingChecklist({ hasDocuments, hasEmbedCode, onDismiss }: OnboardingChecklistProps) {
  const allDone = hasDocuments && hasEmbedCode;
  if (allDone && onDismiss) return null;

  const steps = [
    { done: true, label: 'Sign up', icon: CheckCircle },
    { done: hasDocuments, label: 'Upload FAQ', icon: Upload, to: '/dashboard/documents' },
    { done: hasEmbedCode, label: 'Copy embed code', icon: Copy, to: '/dashboard/embed' },
    { done: allDone, label: 'Go live', icon: Zap },
  ];

  return (
    <Card className="border-blue-200 bg-blue-50/50 dark:bg-blue-950/20 dark:border-blue-800">
      <CardContent className="pt-4 pb-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-4 flex-wrap">
            <span className="text-sm font-medium text-foreground">Quick start (5 min)</span>
            {steps.map((s, i) => (
              <Link
                key={i}
                to={s.to || '#'}
                className={`flex items-center gap-1.5 text-sm ${s.done ? 'text-green-600' : 'text-muted-foreground hover:text-foreground'}`}
              >
                {s.done ? <CheckCircle className="h-4 w-4" /> : <s.icon className="h-4 w-4" />}
                {s.label}
              </Link>
            ))}
          </div>
          {onDismiss && (
            <Button variant="ghost" size="sm" onClick={onDismiss}>
              Dismiss
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
