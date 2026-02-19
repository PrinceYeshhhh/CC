/**
 * Go-to-Market & Growth Engine Configuration
 * Single source of truth for niche, messaging, and GTM strategy.
 *
 * NICHE SELECTION: Shopify D2C brands (direct-to-consumer e-commerce)
 * Focus: "AI support infrastructure for small e-commerce businesses"
 */

export const NICHE = 'shopify_d2c' as const;

export const NICHE_CONFIG = {
  shopify_d2c: {
    name: 'Shopify D2C Brands',
    shortName: 'D2C Brands',
    tagline: 'AI Support That Converts Visitors Into Customers',
    heroHeadline: 'Stop Losing Sales to Support Delays',
    heroSubheadline:
      'Upload your FAQ. Add one line of code. Get 24/7 answers that keep shoppers buying instead of bouncing.',
    problemStatement:
      'Every minute a customer waits for support is a minute they could be comparing you to competitors—or abandoning cart.',
    valueProposition:
      'Instant answers to shipping, returns, sizing, and product questions. Your shoppers get help the moment they need it.',
    howItWorks: [
      { step: 1, title: 'Upload FAQ', description: 'Drop your FAQ PDF or doc. We train in seconds.' },
      { step: 2, title: 'Copy embed code', description: 'One snippet. Paste before </body>.' },
      { step: 3, title: 'Go live', description: 'Your site has instant answers. Done.' },
    ],
    demoFaq: [
      { q: 'What\'s your return policy?', a: '30-day returns, no questions asked. Start your return at account > orders.' },
      { q: 'How long does shipping take?', a: 'Standard 5-7 business days. Express 2-3 days available at checkout.' },
      { q: 'Do you ship internationally?', a: 'Yes. We ship to 50+ countries. Duties may apply.' },
      { q: 'How do I track my order?', a: 'Check your email for a tracking link, or visit account > orders.' },
      { q: 'What if I received the wrong size?', a: 'Exchange is free. Contact support with your order number.' },
    ],
    ctaPrimary: 'Start Free 7-Day Trial',
    ctaSecondary: 'See How It Works',
    testimonialsPlaceholder: [
      { quote: 'Cut support tickets by 60% in the first month.', author: 'D2C founder, skincare brand' },
      { quote: 'Shoppers get answers at 2am. No more abandoned carts from unanswered questions.', author: 'E-commerce manager' },
    ],
  },
  // Future niches (swap NICHE constant to expand)
  clinics: { name: 'Clinics', shortName: 'Clinics' },
  coaching: { name: 'Coaching Institutes', shortName: 'Coaching' },
  real_estate: { name: 'Real Estate Agents', shortName: 'Real Estate' },
  saas_founders: { name: 'SaaS Founders', shortName: 'SaaS' },
  local_services: { name: 'Local Service Businesses', shortName: 'Local Services' },
} as const;

export const currentNiche = NICHE_CONFIG[NICHE as keyof typeof NICHE_CONFIG] ?? NICHE_CONFIG.shopify_d2c;

export const LANDING_PAGE = {
  pricingHeadline: 'Simple pricing. No surprises.',
  freeTrialCta: '7-day free trial • No credit card • Setup in 5 minutes',
  testimonialHeadline: 'Trusted by D2C brands',
  caseStudiesPlaceholder: 'Case studies coming after first 5 paying users.',
} as const;

export const ONBOARDING = {
  steps: ['Sign up', 'Upload FAQ', 'Copy embed code', 'Go live'] as const,
  targetMinutes: 5,
} as const;

export const GROWTH_LOOP = {
  badgeFreeText: 'Powered by CustomerCareGPT',
  badgePaidOptional: true,
  signupUrl: '/register',
} as const;
