import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Upload,
  Copy,
  Zap,
  CheckCircle,
  ArrowRight,
  LayoutDashboard,
} from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import { PostLoginTrialPopup } from '@/components/common/PostLoginTrialPopup';
import { api } from '@/lib/api';
import { currentNiche, LANDING_PAGE } from '@/config/gtm';

export function Home() {
  const navigate = useNavigate();
  const { isAuthenticated, user } = useAuth();
  const [showTrialPopup, setShowTrialPopup] = useState(false);
  const [hasActiveSubscription, setHasActiveSubscription] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(false);
  }, [isAuthenticated]);

  const checkSubscriptionStatus = async () => {
    try {
      setLoading(true);
      const response = await api.get('/billing/status');
      const billingInfo = response.data;
      const hasValidSubscription =
        (billingInfo.plan === 'free_trial' && billingInfo.status === 'trialing') ||
        (billingInfo.plan === 'starter' && billingInfo.status === 'active') ||
        (billingInfo.plan === 'pro' && billingInfo.status === 'active') ||
        (billingInfo.plan === 'enterprise' && billingInfo.status === 'active') ||
        (billingInfo.plan === 'white_label' && billingInfo.status === 'active');
      setHasActiveSubscription(hasValidSubscription);
    } catch (error) {
      console.error('Failed to check subscription status:', error);
      setHasActiveSubscription(false);
    } finally {
      setLoading(false);
    }
  };

  const handleStartTrial = () => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    if (hasActiveSubscription) {
      navigate('/dashboard');
      return;
    }
    setShowTrialPopup(true);
  };

  const handleTrialSuccess = () => {
    setShowTrialPopup(false);
    navigate('/dashboard/documents');
  };

  const niche = currentNiche as {
    heroHeadline: string;
    heroSubheadline: string;
    problemStatement: string;
    valueProposition: string;
    howItWorks: { step: number; title: string; description: string }[];
    ctaPrimary: string;
    ctaSecondary: string;
  };

  return (
    <div className="min-h-screen">
      {/* Hero Section — Clear problem, simple value prop */}
      <section className="relative bg-gradient-to-br from-primary/10 via-background to-accent/10 dark:from-primary/20 dark:via-background dark:to-accent/5 py-20 lg:py-32 animate-fade-in">
        <div className="absolute inset-0 bg-grid-pattern opacity-5" />
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center">
            <h1 className="text-4xl md:text-6xl lg:text-7xl font-bold text-foreground mb-6 animate-slide-up">
              {niche.heroHeadline}
            </h1>
            <p className="text-lg md:text-xl text-muted-foreground mb-8 max-w-3xl mx-auto animate-slide-up">
              {niche.heroSubheadline}
            </p>
            <div className="flex flex-col sm:flex-row gap-3 sm:gap-4 justify-center animate-slide-up px-2">
              {isAuthenticated && hasActiveSubscription ? (
                <Button
                  size="lg"
                  variant="primary"
                  className="text-lg px-8 py-3 w-full sm:w-auto bg-gradient-to-br from-[#4285F4] to-[#A142F4] text-white border-0 hover:brightness-110"
                  onClick={() => navigate('/dashboard')}
                >
                  <LayoutDashboard className="mr-2 h-5 w-5" />
                  Dashboard
                </Button>
              ) : (
                <Button
                  size="lg"
                  variant="primary"
                  className="text-lg px-8 py-3 w-full sm:w-auto bg-gradient-to-br from-[#4285F4] to-[#A142F4] text-white border-0 hover:brightness-110"
                  onClick={handleStartTrial}
                  disabled={loading}
                >
                  {loading ? (
                    <>
                      <div className="mr-2 h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent" />
                      Loading...
                    </>
                  ) : (
                    <>
                      {niche.ctaPrimary}
                      <ArrowRight className="ml-2 h-5 w-5" />
                    </>
                  )}
                </Button>
              )}
              <Link to="/pricing">
                <Button size="lg" variant="outline" className="text-lg px-8 py-3 w-full sm:w-auto">
                  View Pricing
                </Button>
              </Link>
            </div>
            <div className="mt-8 sm:mt-12 flex flex-col sm:flex-row items-center justify-center space-y-2 sm:space-y-0 sm:space-x-6 text-sm text-muted-foreground px-2">
              <div className="flex items-center">
                <CheckCircle className="h-4 w-4 text-green-500 mr-2" />
                Free 7-day trial
              </div>
              <div className="flex items-center">
                <CheckCircle className="h-4 w-4 text-green-500 mr-2" />
                No credit card required
              </div>
              <div className="flex items-center">
                <CheckCircle className="h-4 w-4 text-green-500 mr-2" />
                {LANDING_PAGE.freeTrialCta.split('Setup in ')[1]}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* How It Works — 3 simple steps */}
      <section className="py-20 bg-background">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-16">
            <h2 className="text-3xl md:text-4xl font-bold text-foreground mb-4">
              How It Works
            </h2>
            <p className="text-lg md:text-xl text-muted-foreground max-w-2xl mx-auto">
              Upload FAQ → Copy embed code → Done. No technical setup.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {niche.howItWorks.map((item, index) => (
              <Card key={index} className="text-center hover:shadow-lg transition-all duration-300 hover:-translate-y-1">
                <CardHeader>
                  <div className="mx-auto w-14 h-14 bg-primary/10 dark:bg-primary/20 rounded-full flex items-center justify-center text-icon mb-4">
                    {item.step === 1 && <Upload className="h-7 w-7" />}
                    {item.step === 2 && <Copy className="h-7 w-7" />}
                    {item.step === 3 && <Zap className="h-7 w-7" />}
                  </div>
                  <CardTitle className="text-lg">{item.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <CardDescription>{item.description}</CardDescription>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Problem + Value — Business language only */}
      <section className="py-20 bg-muted/50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-16 items-center">
            <div>
              <h2 className="text-3xl md:text-4xl font-bold text-foreground mb-6">
                The Problem
              </h2>
              <p className="text-lg text-muted-foreground mb-6">{niche.problemStatement}</p>
              <h3 className="text-xl font-semibold text-foreground mb-4">The Solution</h3>
              <p className="text-lg text-muted-foreground">{niche.valueProposition}</p>
            </div>
            <div className="rounded-2xl p-8 text-white shadow-2xl bg-gradient-to-br from-[#4285F4] to-[#A142F4]">
              <div className="space-y-6">
                <div className="bg-white/10 rounded-lg p-4 backdrop-blur-sm">
                  <Zap className="h-8 w-8 mb-2" />
                  <h3 className="text-xl font-semibold mb-2">5 minutes to live</h3>
                  <p className="text-white/80">Sign up, upload FAQ, paste one line of code. Your widget is live.</p>
                </div>
                <div className="bg-white/10 rounded-lg p-4 backdrop-blur-sm">
                  <CheckCircle className="h-8 w-8 mb-2" />
                  <h3 className="text-xl font-semibold mb-2">Answers from your content</h3>
                  <p className="text-white/80">Uses only what you upload. No guesswork, no wrong answers.</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Case Studies / Social Proof — placeholder until first 5 paying users */}
      <section className="py-16 bg-muted/50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h2 className="text-2xl md:text-3xl font-bold text-foreground mb-4">
            {LANDING_PAGE.testimonialHeadline}
          </h2>
          <p className="text-muted-foreground mb-8 max-w-2xl mx-auto">
            {LANDING_PAGE.caseStudiesPlaceholder}
          </p>
        </div>
      </section>

      {/* Pricing CTA — Clarity */}
      <section className="py-20 bg-background">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h2 className="text-3xl md:text-4xl font-bold text-foreground mb-4">
            {LANDING_PAGE.pricingHeadline}
          </h2>
          <p className="text-lg text-muted-foreground mb-8">
            {LANDING_PAGE.freeTrialCta}
          </p>
          <Link to="/pricing">
            <Button
              size="lg"
              className="text-lg px-8 py-3 bg-gradient-to-br from-[#4285F4] to-[#A142F4] text-white border-0 hover:brightness-110"
            >
              See Pricing
              <ArrowRight className="ml-2 h-5 w-5" />
            </Button>
          </Link>
        </div>
      </section>

      {/* CTA Section */}
      <section className="py-20 bg-brand">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h2 className="text-3xl md:text-4xl font-bold text-brand-foreground mb-6">
            Ready to stop losing customers to slow support?
          </h2>
          <p className="text-lg md:text-xl text-brand-foreground/90 mb-8 max-w-2xl mx-auto">
            Join D2C brands using CustomerCareGPT to answer shoppers instantly.
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center">
            {isAuthenticated && hasActiveSubscription ? (
              <Button
                size="lg"
                variant="outline"
                className="text-lg px-8 py-3 w-full sm:w-auto border border-input bg-white text-black hover:brightness-95 dark:bg-white dark:text-black"
                onClick={() => navigate('/dashboard')}
              >
                <LayoutDashboard className="mr-2 h-5 w-5" />
                Go to Dashboard
              </Button>
            ) : (
              <Button
                size="lg"
                variant="outline"
                className="text-lg px-8 py-3 w-full sm:w-auto border border-input bg-white text-black hover:brightness-95 dark:bg-white dark:text-black"
                onClick={handleStartTrial}
                disabled={loading}
              >
                {niche.ctaPrimary}
                <ArrowRight className="ml-2 h-5 w-5" />
              </Button>
            )}
            <Link to="/features">
              <Button
                size="lg"
                variant="outline"
                className="text-lg px-8 py-3 w-full sm:w-auto border border-input bg-white text-black hover:brightness-95 dark:bg-white dark:text-black"
              >
                {niche.ctaSecondary}
              </Button>
            </Link>
          </div>
        </div>
      </section>

      <PostLoginTrialPopup
        isOpen={showTrialPopup}
        onClose={() => setShowTrialPopup(false)}
        onSuccess={handleTrialSuccess}
      />
    </div>
  );
}
