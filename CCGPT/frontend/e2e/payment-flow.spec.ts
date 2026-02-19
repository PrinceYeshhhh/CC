import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('Payment Flow E2E Tests', () => {
  let testHelpers: TestHelpers;

  test.beforeEach(async ({ page }) => {
    testHelpers = new TestHelpers(page);
    
    // Mock authentication
    await testHelpers.mockAuth({
      id: '1',
      username: 'testuser',
      email: 'test@example.com',
      full_name: 'Test User',
      email_verified: true
    });
  });

  test('should display billing page with current plan', async ({ page }) => {
    // Mock billing info
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'free',
      status: 'active',
      current_period_end: null,
      cancel_at_period_end: false,
      usage: {
        queries_used: 50,
        queries_limit: 100,
        documents_used: 2,
        documents_limit: 5,
        storage_used: 1024000,
        storage_limit: 10000000
      },
      billing_portal_url: null
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Verify billing page loads
    await expect(page.getByRole('heading', { name: /billing/i })).toBeVisible();
    
    // Verify current plan is displayed
    await expect(page.getByText('Free Plan')).toBeVisible();
    await expect(page.getByText('50 / 100 queries used')).toBeVisible();
    await expect(page.getByText('2 / 5 documents used')).toBeVisible();
    
    // Verify upgrade buttons are visible
    await expect(page.getByRole('button', { name: /upgrade to pro/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /upgrade to enterprise/i })).toBeVisible();
  });

  test('should initiate Stripe checkout for Pro plan', async ({ page }) => {
    // Mock billing info
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'free',
      status: 'active',
      current_period_end: null,
      cancel_at_period_end: false,
      usage: {
        queries_used: 50,
        queries_limit: 100,
        documents_used: 2,
        documents_limit: 5,
        storage_used: 1024000,
        storage_limit: 10000000
      },
      billing_portal_url: null
    }, 200);

    // Mock Stripe checkout creation
    await testHelpers.mockApiResponse('/api/v1/billing/checkout', {
      checkout_url: 'https://checkout.stripe.com/pay/cs_test_123',
      session_id: 'cs_test_123'
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Click upgrade to Pro button
    await page.getByRole('button', { name: /upgrade to pro/i }).click();
    
    // Wait for checkout creation
    await testHelpers.waitForApiCall('/api/v1/billing/checkout');
    
    // Verify redirect to Stripe checkout
    await expect(page).toHaveURL(/checkout\.stripe\.com/);
    
    // Verify Stripe elements are present
    await expect(page.locator('[data-testid="stripe-checkout"]')).toBeVisible();
  });

  test('should handle successful payment completion', async ({ page }) => {
    // Mock successful payment webhook
    await testHelpers.mockApiResponse('/api/v1/billing/webhook', {
      type: 'checkout.session.completed',
      data: {
        object: {
          id: 'cs_test_123',
          payment_status: 'paid',
          customer: 'cus_test_123',
          subscription: 'sub_test_123'
        }
      }
    }, 200);

    // Mock updated billing info after payment
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'pro',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: false,
      usage: {
        queries_used: 50,
        queries_limit: 1000,
        documents_used: 2,
        documents_limit: 50,
        storage_used: 1024000,
        storage_limit: 100000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    // Simulate successful payment redirect
    await page.goto('/dashboard/billing?payment=success&session_id=cs_test_123');
    
    // Wait for webhook processing
    await testHelpers.waitForApiCall('/api/v1/billing/webhook');
    
    // Verify success message
    await testHelpers.expectToast('Payment successful! Welcome to Pro plan', 'success');
    
    // Verify plan is updated
    await expect(page.getByText('Pro Plan')).toBeVisible();
    await expect(page.getByText('50 / 1000 queries used')).toBeVisible();
    await expect(page.getByText('2 / 50 documents used')).toBeVisible();
    
    // Verify billing portal link is available
    await expect(page.getByRole('link', { name: /manage billing/i })).toBeVisible();
  });

  test('should handle payment failure gracefully', async ({ page }) => {
    // Mock payment failure webhook
    await testHelpers.mockApiResponse('/api/v1/billing/webhook', {
      type: 'checkout.session.expired',
      data: {
        object: {
          id: 'cs_test_123',
          payment_status: 'unpaid',
          customer: 'cus_test_123'
        }
      }
    }, 200);

    // Simulate payment failure redirect
    await page.goto('/dashboard/billing?payment=failed&session_id=cs_test_123');
    
    // Wait for webhook processing
    await testHelpers.waitForApiCall('/api/v1/billing/webhook');
    
    // Verify error message
    await testHelpers.expectToast('Payment failed. Please try again', 'error');
    
    // Verify user is still on free plan
    await expect(page.getByText('Free Plan')).toBeVisible();
  });

  test('should handle subscription cancellation', async ({ page }) => {
    // Mock billing info with active subscription
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'pro',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: false,
      usage: {
        queries_used: 500,
        queries_limit: 1000,
        documents_used: 25,
        documents_limit: 50,
        storage_used: 5000000,
        storage_limit: 100000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    // Mock cancellation request
    await testHelpers.mockApiResponse('/api/v1/billing/cancel', {
      message: 'Subscription will be cancelled at the end of the current period',
      cancel_at_period_end: true
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Click cancel subscription button
    await page.getByRole('button', { name: /cancel subscription/i }).click();
    
    // Confirm cancellation in modal
    await page.getByRole('button', { name: /yes, cancel/i }).click();
    
    // Wait for cancellation request
    await testHelpers.waitForApiCall('/api/v1/billing/cancel');
    
    // Verify cancellation message
    await testHelpers.expectToast('Subscription will be cancelled at the end of the current period', 'info');
    
    // Verify cancellation status is displayed
    await expect(page.getByText('Cancels on Feb 1, 2024')).toBeVisible();
  });

  test('should handle subscription renewal', async ({ page }) => {
    // Mock billing info with cancelled subscription
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'pro',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: true,
      usage: {
        queries_used: 500,
        queries_limit: 1000,
        documents_used: 25,
        documents_limit: 50,
        storage_used: 5000000,
        storage_limit: 100000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    // Mock renewal request
    await testHelpers.mockApiResponse('/api/v1/billing/renew', {
      message: 'Subscription renewed successfully',
      cancel_at_period_end: false
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Click renew subscription button
    await page.getByRole('button', { name: /renew subscription/i }).click();
    
    // Wait for renewal request
    await testHelpers.waitForApiCall('/api/v1/billing/renew');
    
    // Verify renewal message
    await testHelpers.expectToast('Subscription renewed successfully', 'success');
    
    // Verify cancellation status is removed
    await expect(page.getByText('Cancels on Feb 1, 2024')).not.toBeVisible();
  });

  test('should handle billing portal access', async ({ page }) => {
    // Mock billing info with portal access
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'pro',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: false,
      usage: {
        queries_used: 500,
        queries_limit: 1000,
        documents_used: 25,
        documents_limit: 50,
        storage_used: 5000000,
        storage_limit: 100000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Click manage billing button
    await page.getByRole('link', { name: /manage billing/i }).click();
    
    // Verify redirect to billing portal
    await expect(page).toHaveURL(/billing\.stripe\.com/);
  });

  test('should handle usage limits and overages', async ({ page }) => {
    // Mock billing info with high usage
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'pro',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: false,
      usage: {
        queries_used: 950,
        queries_limit: 1000,
        documents_used: 45,
        documents_limit: 50,
        storage_used: 90000000,
        storage_limit: 100000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Verify usage warnings are displayed
    await expect(page.getByText('950 / 1000 queries used')).toBeVisible();
    await expect(page.getByText('45 / 50 documents used')).toBeVisible();
    await expect(page.getByText('90% storage used')).toBeVisible();
    
    // Verify upgrade prompts are shown
    await expect(page.getByText(/approaching limits/i)).toBeVisible();
    await expect(page.getByRole('button', { name: /upgrade to enterprise/i })).toBeVisible();
  });

  test('should handle payment method updates', async ({ page }) => {
    // Mock billing info
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'pro',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: false,
      usage: {
        queries_used: 500,
        queries_limit: 1000,
        documents_used: 25,
        documents_limit: 50,
        storage_used: 5000000,
        storage_limit: 100000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    // Mock payment method update
    await testHelpers.mockApiResponse('/api/v1/billing/payment-method', {
      message: 'Payment method updated successfully',
      payment_method: {
        id: 'pm_test_123',
        type: 'card',
        card: {
          brand: 'visa',
          last4: '4242',
          exp_month: 12,
          exp_year: 2025
        }
      }
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Click update payment method button
    await page.getByRole('button', { name: /update payment method/i }).click();
    
    // Wait for payment method update
    await testHelpers.waitForApiCall('/api/v1/billing/payment-method');
    
    // Verify success message
    await testHelpers.expectToast('Payment method updated successfully', 'success');
    
    // Verify new payment method is displayed
    await expect(page.getByText('Visa ending in 4242')).toBeVisible();
  });

  test('should handle billing errors gracefully', async ({ page }) => {
    // Mock billing error
    await testHelpers.mockApiError('/api/v1/billing/info', {
      detail: 'Billing service temporarily unavailable',
      message: 'Unable to load billing information'
    }, 503);

    await page.goto('/dashboard/billing');
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/billing/info');
    
    // Verify error message
    await testHelpers.expectToast('Billing service temporarily unavailable', 'error');
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry/i })).toBeVisible();
  });

  test('should handle subscription downgrade', async ({ page }) => {
    // Mock billing info with enterprise plan
    await testHelpers.mockApiResponse('/api/v1/billing/info', {
      plan: 'enterprise',
      status: 'active',
      current_period_end: '2024-02-01T00:00:00Z',
      cancel_at_period_end: false,
      usage: {
        queries_used: 5000,
        queries_limit: 10000,
        documents_used: 200,
        documents_limit: 500,
        storage_used: 500000000,
        storage_limit: 1000000000
      },
      billing_portal_url: 'https://billing.stripe.com/p/login/test_123'
    }, 200);

    // Mock downgrade request
    await testHelpers.mockApiResponse('/api/v1/billing/downgrade', {
      message: 'Subscription will be downgraded to Pro plan at the end of the current period',
      new_plan: 'pro'
    }, 200);

    await page.goto('/dashboard/billing');
    
    // Click downgrade button
    await page.getByRole('button', { name: /downgrade to pro/i }).click();
    
    // Confirm downgrade in modal
    await page.getByRole('button', { name: /yes, downgrade/i }).click();
    
    // Wait for downgrade request
    await testHelpers.waitForApiCall('/api/v1/billing/downgrade');
    
    // Verify downgrade message
    await testHelpers.expectToast('Subscription will be downgraded to Pro plan at the end of the current period', 'info');
    
    // Verify downgrade status is displayed
    await expect(page.getByText('Downgrades to Pro on Feb 1, 2024')).toBeVisible();
  });
});
