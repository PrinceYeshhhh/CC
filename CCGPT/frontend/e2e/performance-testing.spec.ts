import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('Performance and Load Testing E2E Tests', () => {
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

  test('should load dashboard within performance budget', async ({ page }) => {
    // Mock dashboard data
    await testHelpers.mockApiResponse('/api/v1/analytics/summary', {
      total_documents: 100,
      total_sessions: 50,
      total_messages: 200,
      active_sessions: 5,
      avg_response_time: 1.2,
      avg_confidence: 'high',
      top_questions: [
        { question: 'How do I reset my password?', count: 25 },
        { question: 'What are your business hours?', count: 20 }
      ]
    }, 200);

    const startTime = Date.now();
    
    await page.goto('/dashboard');
    
    // Wait for dashboard to be fully loaded
    await expect(page.getByRole('heading', { name: /dashboard/i })).toBeVisible();
    await expect(page.getByText('100')).toBeVisible(); // Total documents
    
    const loadTime = Date.now() - startTime;
    
    // Verify load time is within budget (2 seconds)
    expect(loadTime).toBeLessThan(2000);
    
    // Verify performance metrics are tracked
    const performanceMetrics = await page.evaluate(() => {
      const navigation = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming;
      return {
        domContentLoaded: navigation.domContentLoadedEventEnd - navigation.domContentLoadedEventStart,
        loadComplete: navigation.loadEventEnd - navigation.loadEventStart,
        totalLoadTime: navigation.loadEventEnd - navigation.fetchStart
      };
    });
    
    expect(performanceMetrics.totalLoadTime).toBeLessThan(2000);
  });

  test('should handle large document lists efficiently', async ({ page }) => {
    // Mock large document list
    const largeDocumentList = Array.from({ length: 1000 }, (_, i) => ({
      id: `doc-${i}`,
      filename: `document-${i}.pdf`,
      status: 'active',
      created_at: '2024-01-01T00:00:00Z',
      size: 1024000
    }));

    await testHelpers.mockApiResponse('/api/v1/documents/', largeDocumentList, 200);

    const startTime = Date.now();
    
    await page.goto('/dashboard/documents');
    
    // Wait for documents to load
    await expect(page.getByText('document-0.pdf')).toBeVisible();
    
    const loadTime = Date.now() - startTime;
    
    // Verify load time is reasonable even with large dataset
    expect(loadTime).toBeLessThan(5000);
    
    // Verify pagination is working
    await expect(page.getByText(/page 1 of/i)).toBeVisible();
    
    // Verify virtual scrolling is working (only visible items are rendered)
    const renderedItems = await page.locator('[data-testid="document-item"]').count();
    expect(renderedItems).toBeLessThan(1000); // Should be less than total due to virtualization
  });

  test('should handle rapid chat message sending', async ({ page }) => {
    // Mock chat API
    await testHelpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-123',
      user_label: 'Test Customer'
    }, 201);

    await testHelpers.mockApiResponse('/api/v1/chat/message', {
      message: 'Response message',
      message_id: 'msg-123',
      sources: [],
      confidence: 'high'
    }, 200);

    await page.goto('/dashboard/chat');
    
    // Create chat session
    await page.getByRole('button', { name: /new chat/i }).click();
    
    const startTime = Date.now();
    
    // Send multiple messages rapidly
    const messages = ['Hello', 'How are you?', 'What can you help with?', 'Tell me about your services'];
    
    for (const message of messages) {
      await page.getByPlaceholder(/type your message/i).fill(message);
      await page.getByRole('button', { name: /send/i }).click();
      
      // Wait for message to be sent
      await expect(page.getByText(message)).toBeVisible();
    }
    
    const totalTime = Date.now() - startTime;
    
    // Verify all messages were sent within reasonable time
    expect(totalTime).toBeLessThan(10000); // 10 seconds for 4 messages
    
    // Verify UI remains responsive
    await expect(page.getByPlaceholder(/type your message/i)).toBeEnabled();
  });

  test('should handle concurrent file uploads efficiently', async ({ page }) => {
    // Mock file upload API
    await testHelpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-123',
      job_id: 'job-456',
      message: 'File uploaded successfully',
      status: 'processing'
    }, 201);

    await page.goto('/dashboard/documents');
    
    const startTime = Date.now();
    
    // Upload multiple files concurrently
    const files = Array.from({ length: 10 }, (_, i) => 
      new File([`Content ${i}`], `file-${i}.pdf`, { type: 'application/pdf' })
    );
    
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles(files);
    
    // Wait for all uploads to complete
    await page.waitForFunction(() => {
      const progressBars = document.querySelectorAll('[data-testid="upload-progress"]');
      return progressBars.length === 0; // All uploads completed
    }, { timeout: 30000 });
    
    const totalTime = Date.now() - startTime;
    
    // Verify all files were uploaded within reasonable time
    expect(totalTime).toBeLessThan(30000); // 30 seconds for 10 files
    
    // Verify all files appear in the list
    for (let i = 0; i < 10; i++) {
      await expect(page.getByText(`file-${i}.pdf`)).toBeVisible();
    }
  });

  test('should handle memory usage efficiently during long sessions', async ({ page }) => {
    // Mock chat API
    await testHelpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-123',
      user_label: 'Test Customer'
    }, 201);

    await testHelpers.mockApiResponse('/api/v1/chat/message', {
      message: 'Response message',
      message_id: 'msg-123',
      sources: [],
      confidence: 'high'
    }, 200);

    await page.goto('/dashboard/chat');
    
    // Create chat session
    await page.getByRole('button', { name: /new chat/i }).click();
    
    // Send many messages to test memory usage
    const messageCount = 100;
    const startTime = Date.now();
    
    for (let i = 0; i < messageCount; i++) {
      await page.getByPlaceholder(/type your message/i).fill(`Message ${i}`);
      await page.getByRole('button', { name: /send/i }).click();
      
      // Wait for message to be sent
      await expect(page.getByText(`Message ${i}`)).toBeVisible();
    }
    
    const totalTime = Date.now() - startTime;
    
    // Verify all messages were sent within reasonable time
    expect(totalTime).toBeLessThan(60000); // 1 minute for 100 messages
    
    // Verify memory usage is reasonable
    const memoryUsage = await page.evaluate(() => {
      if ('memory' in performance) {
        return (performance as any).memory.usedJSHeapSize;
      }
      return null;
    });
    
    if (memoryUsage) {
      // Verify memory usage is less than 100MB
      expect(memoryUsage).toBeLessThan(100 * 1024 * 1024);
    }
    
    // Verify UI remains responsive
    await expect(page.getByPlaceholder(/type your message/i)).toBeEnabled();
  });

  test('should handle analytics dashboard with large datasets', async ({ page }) => {
    // Mock large analytics dataset
    const largeAnalyticsData = {
      total_documents: 10000,
      total_sessions: 5000,
      total_messages: 50000,
      active_sessions: 100,
      avg_response_time: 1.2,
      avg_confidence: 'high',
      top_questions: Array.from({ length: 100 }, (_, i) => ({
        question: `Question ${i}`,
        count: Math.floor(Math.random() * 1000)
      })),
      daily_usage: Array.from({ length: 365 }, (_, i) => ({
        date: new Date(Date.now() - i * 24 * 60 * 60 * 1000).toISOString().split('T')[0],
        queries: Math.floor(Math.random() * 1000)
      }))
    };

    await testHelpers.mockApiResponse('/api/v1/analytics/summary', largeAnalyticsData, 200);

    const startTime = Date.now();
    
    await page.goto('/dashboard/analytics');
    
    // Wait for analytics to load
    await expect(page.getByText('10000')).toBeVisible(); // Total documents
    await expect(page.getByText('5000')).toBeVisible(); // Total sessions
    
    const loadTime = Date.now() - startTime;
    
    // Verify load time is reasonable even with large dataset
    expect(loadTime).toBeLessThan(5000);
    
    // Verify charts are rendered
    await expect(page.locator('[data-testid="analytics-chart"]')).toBeVisible();
    
    // Verify pagination is working for large datasets
    await expect(page.getByText(/page 1 of/i)).toBeVisible();
  });

  test('should handle search performance with large datasets', async ({ page }) => {
    // Mock large document list
    const largeDocumentList = Array.from({ length: 10000 }, (_, i) => ({
      id: `doc-${i}`,
      filename: `document-${i}.pdf`,
      status: 'active',
      created_at: '2024-01-01T00:00:00Z',
      size: 1024000,
      content: `This is document ${i} with some content for searching`
    }));

    await testHelpers.mockApiResponse('/api/v1/documents/', largeDocumentList, 200);

    await page.goto('/dashboard/documents');
    
    const startTime = Date.now();
    
    // Perform search
    await page.getByPlaceholder(/search documents/i).fill('document 5000');
    await page.getByRole('button', { name: /search/i }).click();
    
    // Wait for search results
    await expect(page.getByText('document-5000.pdf')).toBeVisible();
    
    const searchTime = Date.now() - startTime;
    
    // Verify search is fast even with large dataset
    expect(searchTime).toBeLessThan(2000);
    
    // Verify search results are accurate
    await expect(page.getByText('document-5000.pdf')).toBeVisible();
  });

  test('should handle real-time updates efficiently', async ({ page }) => {
    let updateCount = 0;

    // Mock WebSocket with frequent updates
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.OPEN;
          this.send = test.fn();
          this.close = test.fn();
          this.addEventListener = (event: string, callback: Function) => {
            if (event === 'message') {
              this.onmessage = callback;
            }
          };
          this.removeEventListener = test.fn();
          
          setTimeout(() => {
            this.onopen?.({ type: 'open' });
            (window as any).__websocketConnected = true;
            
            // Simulate frequent updates
            const interval = setInterval(() => {
              updateCount++;
              (window as any).__updateCount = updateCount;
              
              const update = {
                type: 'status_update',
                data: {
                  active_sessions: Math.floor(Math.random() * 100),
                  timestamp: new Date().toISOString()
                }
              };
              
              this.onmessage?.({ 
                type: 'message', 
                data: JSON.stringify(update) 
              });
              
              if (updateCount >= 100) {
                clearInterval(interval);
              }
            }, 100);
          }, 100);
        }
      };
    });

    await page.goto('/dashboard');
    
    // Wait for WebSocket connection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Wait for updates to complete
    await page.waitForFunction(() => {
      return (window as any).__updateCount >= 100;
    }, { timeout: 15000 });
    
    // Verify updates were processed efficiently
    expect(updateCount).toBeGreaterThanOrEqual(100);
    
    // Verify UI remains responsive
    await expect(page.getByRole('heading', { name: /dashboard/i })).toBeVisible();
  });

  test('should handle concurrent user actions efficiently', async ({ page }) => {
    // Mock APIs
    await testHelpers.mockApiResponse('/api/v1/documents/', [], 200);
    await testHelpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-123',
      user_label: 'Test Customer'
    }, 201);
    await testHelpers.mockApiResponse('/api/v1/analytics/summary', {
      total_documents: 100,
      total_sessions: 50,
      total_messages: 200,
      active_sessions: 5,
      avg_response_time: 1.2,
      avg_confidence: 'high',
      top_questions: []
    }, 200);

    const startTime = Date.now();
    
    // Perform concurrent actions
    const actions = [
      page.goto('/dashboard/documents'),
      page.goto('/dashboard/chat'),
      page.goto('/dashboard/analytics')
    ];
    
    await Promise.all(actions);
    
    const totalTime = Date.now() - startTime;
    
    // Verify all pages loaded within reasonable time
    expect(totalTime).toBeLessThan(5000);
    
    // Verify all pages are functional
    await expect(page.getByRole('heading', { name: /analytics/i })).toBeVisible();
  });

  test('should handle resource cleanup efficiently', async ({ page }) => {
    // Mock APIs
    await testHelpers.mockApiResponse('/api/v1/documents/', [
      { id: '1', filename: 'test.pdf', status: 'active' }
    ], 200);

    await page.goto('/dashboard/documents');
    
    // Wait for page to load
    await expect(page.getByText('test.pdf')).toBeVisible();
    
    // Navigate away and back to test cleanup
    await page.goto('/dashboard/chat');
    await page.goto('/dashboard/documents');
    
    // Verify page loads quickly on return
    const startTime = Date.now();
    await expect(page.getByText('test.pdf')).toBeVisible();
    const loadTime = Date.now() - startTime;
    
    // Verify return load time is fast (cached)
    expect(loadTime).toBeLessThan(1000);
    
    // Verify memory usage is reasonable
    const memoryUsage = await page.evaluate(() => {
      if ('memory' in performance) {
        return (performance as any).memory.usedJSHeapSize;
      }
      return null;
    });
    
    if (memoryUsage) {
      // Verify memory usage is less than 50MB
      expect(memoryUsage).toBeLessThan(50 * 1024 * 1024);
    }
  });

  test('should handle network throttling gracefully', async ({ page }) => {
    // Simulate slow network
    await page.route('**/api/**', async (route) => {
      // Add delay to simulate slow network
      await new Promise(resolve => setTimeout(resolve, 1000));
      await route.continue();
    });

    const startTime = Date.now();
    
    await page.goto('/dashboard');
    
    // Wait for page to load
    await expect(page.getByRole('heading', { name: /dashboard/i })).toBeVisible();
    
    const loadTime = Date.now() - startTime;
    
    // Verify page loads within reasonable time even with slow network
    expect(loadTime).toBeLessThan(10000);
    
    // Verify loading indicators are shown
    await expect(page.getByText(/loading/i)).toBeVisible();
  });

  test('should handle CPU-intensive operations efficiently', async ({ page }) => {
    // Mock CPU-intensive operation (large data processing)
    const largeData = Array.from({ length: 10000 }, (_, i) => ({
      id: i,
      value: Math.random() * 1000,
      timestamp: new Date().toISOString()
    }));

    await testHelpers.mockApiResponse('/api/v1/analytics/process', {
      processed_data: largeData,
      processing_time: 2.5
    }, 200);

    const startTime = Date.now();
    
    await page.goto('/dashboard/analytics');
    
    // Trigger CPU-intensive operation
    await page.getByRole('button', { name: /process data/i }).click();
    
    // Wait for processing to complete
    await expect(page.getByText(/processing complete/i)).toBeVisible();
    
    const processingTime = Date.now() - startTime;
    
    // Verify processing completes within reasonable time
    expect(processingTime).toBeLessThan(10000);
    
    // Verify UI remains responsive during processing
    await expect(page.getByRole('button', { name: /process data/i })).toBeEnabled();
  });
});
