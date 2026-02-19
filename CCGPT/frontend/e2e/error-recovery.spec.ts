import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('Error Recovery and Network Failure E2E Tests', () => {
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

  test('should handle network disconnection during API calls', async ({ page }) => {
    let networkDisconnected = false;

    // Mock network disconnection
    await page.route('**/api/**', async (route) => {
      if (!networkDisconnected) {
        networkDisconnected = true;
        (window as any).__networkDisconnected = true;
        // Simulate network failure
        await route.abort('failed');
      }
    });

    await page.goto('/dashboard/documents');
    
    // Wait for network disconnection
    await page.waitForFunction(() => {
      return (window as any).__networkDisconnected === true;
    }, { timeout: 5000 });
    
    // Verify network error message is displayed
    await expect(page.getByText(/network error/i)).toBeVisible();
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry/i })).toBeVisible();
    
    // Verify offline indicator is shown
    await expect(page.getByText(/offline/i)).toBeVisible();
  });

  test('should handle server errors (500) gracefully', async ({ page }) => {
    // Mock server error
    await testHelpers.mockApiError('/api/v1/documents/', {
      detail: 'Internal server error',
      message: 'Something went wrong on our end'
    }, 500);

    await page.goto('/dashboard/documents');
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/');
    
    // Verify server error message is displayed
    await testHelpers.expectToast('Internal server error', 'error');
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry/i })).toBeVisible();
    
    // Verify error boundary is working
    await expect(page.getByText(/something went wrong/i)).toBeVisible();
  });

  test('should handle authentication errors (401) and redirect to login', async ({ page }) => {
    // Mock authentication error
    await testHelpers.mockApiError('/api/v1/documents/', {
      detail: 'Unauthorized',
      message: 'Please log in to continue'
    }, 401);

    await page.goto('/dashboard/documents');
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/');
    
    // Verify redirect to login page
    await expect(page).toHaveURL('/login');
    
    // Verify authentication error message is displayed
    await expect(page.getByText(/please log in/i)).toBeVisible();
  });

  test('should handle rate limiting errors (429) with retry logic', async ({ page }) => {
    let retryAttempts = 0;

    // Mock rate limiting with retry logic
    await page.route('**/api/v1/chat/message', async (route) => {
      retryAttempts++;
      if (retryAttempts < 3) {
        await route.fulfill({
          status: 429,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Rate limit exceeded',
            message: 'Too many requests. Please try again later.',
            retry_after: 1
          })
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            message: 'Hello! How can I help?',
            message_id: 'msg_123'
          })
        });
      }
    });

    await page.goto('/dashboard/chat');
    
    // Send a message
    await page.getByPlaceholder(/type your message/i).fill('Hello');
    await page.getByRole('button', { name: /send/i }).click();
    
    // Wait for rate limit error
    await testHelpers.waitForApiCall('/api/v1/chat/message');
    
    // Verify rate limit error message is displayed
    await testHelpers.expectToast('Rate limit exceeded', 'error');
    
    // Verify retry countdown is shown
    await expect(page.getByText(/retry in/i)).toBeVisible();
    
    // Wait for automatic retry
    await page.waitForFunction(() => retryAttempts >= 3, { timeout: 10000 });
    
    // Verify message is eventually sent successfully
    await expect(page.getByText('Hello! How can I help?')).toBeVisible();
  });

  test('should handle service unavailable errors (503) with fallback', async ({ page }) => {
    // Mock service unavailable error
    await testHelpers.mockApiError('/api/v1/analytics/summary', {
      detail: 'Service temporarily unavailable',
      message: 'Analytics service is currently down for maintenance'
    }, 503);

    await page.goto('/dashboard/analytics');
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/analytics/summary');
    
    // Verify service unavailable message is displayed
    await testHelpers.expectToast('Service temporarily unavailable', 'error');
    
    // Verify fallback content is shown
    await expect(page.getByText(/analytics temporarily unavailable/i)).toBeVisible();
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry/i })).toBeVisible();
  });

  test('should handle timeout errors with retry mechanism', async ({ page }) => {
    let timeoutOccurred = false;

    // Mock timeout error
    await page.route('**/api/v1/documents/upload', async (route) => {
      if (!timeoutOccurred) {
        timeoutOccurred = true;
        (window as any).__timeoutOccurred = true;
        await route.fulfill({
          status: 408,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Request timeout',
            message: 'The request took too long to complete'
          })
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            document_id: 'doc-123',
            message: 'File uploaded successfully'
          })
        });
      }
    });

    await page.goto('/dashboard/documents');
    
    // Upload a file
    const file = new File(['Content'], 'test.pdf', { type: 'application/pdf' });
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for timeout error
    await page.waitForFunction(() => {
      return (window as any).__timeoutOccurred === true;
    }, { timeout: 5000 });
    
    // Verify timeout error message is displayed
    await testHelpers.expectToast('Request timeout', 'error');
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry upload/i })).toBeVisible();
    
    // Click retry button
    await page.getByRole('button', { name: /retry upload/i }).click();
    
    // Wait for successful retry
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify file is uploaded successfully
    await expect(page.getByText('test.pdf')).toBeVisible();
  });

  test('should handle database connection errors with graceful degradation', async ({ page }) => {
    // Mock database connection error
    await testHelpers.mockApiError('/api/v1/documents/', {
      detail: 'Database connection failed',
      message: 'Unable to connect to database. Some features may be unavailable.'
    }, 503);

    await page.goto('/dashboard/documents');
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/');
    
    // Verify database error message is displayed
    await testHelpers.expectToast('Database connection failed', 'error');
    
    // Verify graceful degradation message
    await expect(page.getByText(/some features may be unavailable/i)).toBeVisible();
    
    // Verify fallback UI is shown
    await expect(page.getByText(/offline mode/i)).toBeVisible();
  });

  test('should handle memory errors with cleanup', async ({ page }) => {
    // Mock memory error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'Insufficient memory',
      message: 'File too large for processing. Please try a smaller file.'
    }, 413);

    await page.goto('/dashboard/documents');
    
    // Upload a large file
    const largeFile = new File(['A'.repeat(100 * 1024 * 1024)], 'large.pdf', {
      type: 'application/pdf'
    });
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([largeFile]);
    
    // Wait for memory error
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify memory error message is displayed
    await testHelpers.expectToast('Insufficient memory', 'error');
    
    // Verify cleanup message
    await expect(page.getByText(/file too large/i)).toBeVisible();
    
    // Verify file is not added to list
    await expect(page.getByText('large.pdf')).not.toBeVisible();
  });

  test('should handle concurrent error scenarios', async ({ page }) => {
    let errorCount = 0;

    // Mock multiple concurrent errors
    await page.route('**/api/**', async (route) => {
      errorCount++;
      const url = route.request().url();
      
      if (url.includes('/documents/')) {
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Documents service error',
            message: 'Unable to load documents'
          })
        });
      } else if (url.includes('/chat/')) {
        await route.fulfill({
          status: 503,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Chat service unavailable',
            message: 'Chat service is temporarily down'
          })
        });
      } else if (url.includes('/analytics/')) {
        await route.fulfill({
          status: 429,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Analytics rate limited',
            message: 'Too many analytics requests'
          })
        });
      }
    });

    // Navigate through different sections to trigger multiple errors
    await page.goto('/dashboard/documents');
    await page.goto('/dashboard/chat');
    await page.goto('/dashboard/analytics');
    
    // Wait for multiple errors
    await page.waitForFunction(() => errorCount >= 3, { timeout: 10000 });
    
    // Verify error handling is working for all services
    await expect(page.getByText(/documents service error/i)).toBeVisible();
    await expect(page.getByText(/chat service unavailable/i)).toBeVisible();
    await expect(page.getByText(/analytics rate limited/i)).toBeVisible();
  });

  test('should handle error recovery with state restoration', async ({ page }) => {
    let errorOccurred = false;
    let stateRestored = false;

    // Mock error with state restoration
    await page.route('**/api/v1/documents/', async (route) => {
      if (!errorOccurred) {
        errorOccurred = true;
        (window as any).__errorOccurred = true;
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Temporary error',
            message: 'Service will be restored shortly'
          })
        });
      } else {
        stateRestored = true;
        (window as any).__stateRestored = true;
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            { id: '1', filename: 'test.pdf', status: 'active' }
          ])
        });
      }
    });

    await page.goto('/dashboard/documents');
    
    // Wait for error
    await page.waitForFunction(() => {
      return (window as any).__errorOccurred === true;
    }, { timeout: 5000 });
    
    // Verify error message is displayed
    await testHelpers.expectToast('Temporary error', 'error');
    
    // Click retry button
    await page.getByRole('button', { name: /retry/i }).click();
    
    // Wait for state restoration
    await page.waitForFunction(() => {
      return (window as any).__stateRestored === true;
    }, { timeout: 10000 });
    
    // Verify state is restored
    await expect(page.getByText('test.pdf')).toBeVisible();
  });

  test('should handle network reconnection with automatic retry', async ({ page }) => {
    let networkReconnected = false;

    // Mock network reconnection
    await page.route('**/api/**', async (route) => {
      if (!networkReconnected) {
        // Simulate network failure
        await route.abort('failed');
      } else {
        // Simulate network recovery
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            { id: '1', filename: 'test.pdf', status: 'active' }
          ])
        });
      }
    });

    // Simulate network reconnection after 3 seconds
    setTimeout(() => {
      networkReconnected = true;
      (window as any).__networkReconnected = true;
    }, 3000);

    await page.goto('/dashboard/documents');
    
    // Wait for network reconnection
    await page.waitForFunction(() => {
      return (window as any).__networkReconnected === true;
    }, { timeout: 10000 });
    
    // Verify network reconnection message
    await expect(page.getByText(/network reconnected/i)).toBeVisible();
    
    // Verify data is loaded after reconnection
    await expect(page.getByText('test.pdf')).toBeVisible();
  });

  test('should handle error boundaries and component recovery', async ({ page }) => {
    // Mock error that triggers error boundary
    await page.route('**/api/v1/documents/', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({
          detail: 'Critical error',
          message: 'Something went wrong'
        })
      });
    });

    await page.goto('/dashboard/documents');
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/');
    
    // Verify error boundary is triggered
    await expect(page.getByText(/something went wrong/i)).toBeVisible();
    
    // Verify error boundary UI is shown
    await expect(page.getByText(/error boundary/i)).toBeVisible();
    
    // Verify reload button is available
    await expect(page.getByRole('button', { name: /reload page/i })).toBeVisible();
  });

  test('should handle partial data loading with error states', async ({ page }) => {
    // Mock partial data loading with some errors
    await page.route('**/api/v1/documents/', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          { id: '1', filename: 'test1.pdf', status: 'active' },
          { id: '2', filename: 'test2.pdf', status: 'error', error: 'Processing failed' }
        ])
      });
    });

    await page.goto('/dashboard/documents');
    
    // Wait for data to load
    await testHelpers.waitForApiCall('/api/v1/documents/');
    
    // Verify successful documents are shown
    await expect(page.getByText('test1.pdf')).toBeVisible();
    
    // Verify error documents are shown with error state
    await expect(page.getByText('test2.pdf')).toBeVisible();
    await expect(page.getByText('Processing failed')).toBeVisible();
    
    // Verify error indicators are shown
    await expect(page.getByText(/error/i)).toBeVisible();
  });
});
