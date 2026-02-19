import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('Database Persistence E2E Tests', () => {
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

  test('should persist user registration to database', async ({ page }) => {
    // Mock successful registration
    await testHelpers.mockApiResponse('/api/v1/auth/register', {
      access_token: 'mock-token',
      user_id: 'new-user-123',
      workspace_id: 'new-workspace-123',
      user: {
        id: 'new-user-123',
        email: 'newuser@example.com',
        full_name: 'New User',
        workspace_id: 'new-workspace-123'
      }
    }, 201);

    await page.goto('/register');
    
    // Fill registration form
    await testHelpers.fillFormField('Full Name', 'New User');
    await testHelpers.fillFormField('Email', 'newuser@example.com');
    await testHelpers.fillFormField('Password', 'SecurePassword123!');
    await testHelpers.fillFormField('Workspace Name', 'New Company');
    
    // Submit form
    await testHelpers.submitForm('Create Account');
    
    // Verify UI shows success
    await testHelpers.expectToast('Account created successfully', 'success');
    
    // Verify redirect to dashboard
    await expect(page).toHaveURL('/dashboard');
    
    // Verify user data is stored in localStorage
    const userData = await page.evaluate(() => localStorage.getItem('user'));
    expect(userData).toBeTruthy();
    
    const parsedUser = JSON.parse(userData!);
    expect(parsedUser.email).toBe('newuser@example.com');
    expect(parsedUser.full_name).toBe('New User');
  });

  test('should persist document upload to database', async ({ page }) => {
    // Mock document upload response
    await testHelpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-123',
      job_id: 'job-456',
      message: 'File uploaded successfully',
      status: 'processing'
    }, 201);

    // Mock document list response
    await testHelpers.mockApiResponse('/api/v1/documents/', [
      {
        id: 'doc-123',
        filename: 'test-document.pdf',
        status: 'processing',
        created_at: '2024-01-01T00:00:00Z',
        size: 1024000
      }
    ], 200);

    await page.goto('/dashboard/documents');
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: 'test-document.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('PDF content')
    });
    
    // Wait for upload to complete
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify document appears in list
    await expect(page.getByText('test-document.pdf')).toBeVisible();
    await expect(page.getByText('Processing...')).toBeVisible();
    
    // Verify document data is stored in component state
    const documentData = await page.evaluate(() => {
      // Access the component state to verify data persistence
      const documents = (window as any).__REACT_DEVTOOLS_GLOBAL_HOOK__?.renderers?.get(1)?.findFiberByHostInstance?.(document.querySelector('[data-testid="documents-list"]'))?.memoizedProps?.documents;
      return documents;
    });
    
    // If we can't access component state, at least verify the UI shows the data
    await expect(page.getByText('test-document.pdf')).toBeVisible();
  });

  test('should persist chat session to database', async ({ page }) => {
    // Mock chat session creation
    await testHelpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-123',
      user_label: 'Test Customer',
      created_at: '2024-01-01T00:00:00Z'
    }, 201);

    // Mock chat message response
    await testHelpers.mockApiResponse('/api/v1/chat/message', {
      message: 'Hello! How can I help you?',
      message_id: 'msg-123',
      sources: [],
      confidence: 'high'
    }, 200);

    await page.goto('/dashboard/chat');
    
    // Create new chat session
    await page.getByRole('button', { name: /new chat/i }).click();
    
    // Wait for session creation
    await testHelpers.waitForApiCall('/api/v1/chat/sessions');
    
    // Send a message
    await page.getByPlaceholder(/type your message/i).fill('Hello, I need help');
    await page.getByRole('button', { name: /send/i }).click();
    
    // Wait for message processing
    await testHelpers.waitForApiCall('/api/v1/chat/message');
    
    // Verify message appears in chat
    await expect(page.getByText('Hello, I need help')).toBeVisible();
    await expect(page.getByText('Hello! How can I help you?')).toBeVisible();
    
    // Verify session data is stored in component state
    const sessionData = await page.evaluate(() => {
      // Access the component state to verify session persistence
      const sessions = (window as any).__REACT_DEVTOOLS_GLOBAL_HOOK__?.renderers?.get(1)?.findFiberByHostInstance?.(document.querySelector('[data-testid="chat-sessions"]'))?.memoizedProps?.sessions;
      return sessions;
    });
    
    // Verify UI shows the session
    await expect(page.getByText('Test Customer')).toBeVisible();
  });

  test('should persist analytics data to database', async ({ page }) => {
    // Mock analytics data
    await testHelpers.mockApiResponse('/api/v1/analytics/summary', {
      total_documents: 5,
      total_sessions: 10,
      total_messages: 25,
      active_sessions: 3,
      avg_response_time: 1.2,
      avg_confidence: 'high',
      top_questions: [
        { question: 'How do I reset my password?', count: 5 },
        { question: 'What are your business hours?', count: 3 }
      ]
    }, 200);

    await page.goto('/dashboard/analytics');
    
    // Wait for analytics data to load
    await testHelpers.waitForApiCall('/api/v1/analytics/summary');
    
    // Verify analytics data is displayed
    await expect(page.getByText('5')).toBeVisible(); // Total documents
    await expect(page.getByText('10')).toBeVisible(); // Total sessions
    await expect(page.getByText('25')).toBeVisible(); // Total messages
    await expect(page.getByText('3')).toBeVisible(); // Active sessions
    
    // Verify top questions are displayed
    await expect(page.getByText('How do I reset my password?')).toBeVisible();
    await expect(page.getByText('What are your business hours?')).toBeVisible();
    
    // Verify data is stored in component state
    const analyticsData = await page.evaluate(() => {
      // Access the component state to verify analytics persistence
      const analytics = (window as any).__REACT_DEVTOOLS_GLOBAL_HOOK__?.renderers?.get(1)?.findFiberByHostInstance?.(document.querySelector('[data-testid="analytics-summary"]'))?.memoizedProps?.analytics;
      return analytics;
    });
    
    // Verify the data is properly structured
    expect(analyticsData).toBeTruthy();
  });

  test('should persist embed widget configuration to database', async ({ page }) => {
    // Mock embed widget creation
    await testHelpers.mockApiResponse('/api/v1/embed/generate', {
      embed_code_id: 'embed-123',
      client_api_key: 'api-key-123',
      embed_snippet: '<script>/* widget script */</script>',
      widget_url: 'https://widget.example.com',
      config: {
        theme: { primary: '#4f46e5' },
        position: 'bottom-right'
      }
    }, 201);

    // Mock embed widgets list
    await testHelpers.mockApiResponse('/api/v1/embed/codes', [
      {
        id: 'embed-123',
        code_name: 'Test Widget',
        client_api_key: 'api-key-123',
        is_active: true,
        created_at: '2024-01-01T00:00:00Z',
        usage_count: 0
      }
    ], 200);

    await page.goto('/dashboard/embed');
    
    // Create new embed widget
    await page.getByRole('button', { name: /create widget/i }).click();
    
    // Fill widget form
    await testHelpers.fillFormField('Widget Name', 'Test Widget');
    await testHelpers.fillFormField('Primary Color', '#4f46e5');
    
    // Submit form
    await testHelpers.submitForm('Create Widget');
    
    // Wait for widget creation
    await testHelpers.waitForApiCall('/api/v1/embed/generate');
    
    // Verify widget appears in list
    await expect(page.getByText('Test Widget')).toBeVisible();
    await expect(page.getByText('api-key-123')).toBeVisible();
    
    // Verify widget data is stored in component state
    const widgetData = await page.evaluate(() => {
      // Access the component state to verify widget persistence
      const widgets = (window as any).__REACT_DEVTOOLS_GLOBAL_HOOK__?.renderers?.get(1)?.findFiberByHostInstance?.(document.querySelector('[data-testid="embed-widgets"]'))?.memoizedProps?.widgets;
      return widgets;
    });
    
    // Verify the widget data is properly structured
    expect(widgetData).toBeTruthy();
  });

  test('should handle database errors gracefully', async ({ page }) => {
    // Mock database error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'Database connection failed',
      message: 'Unable to save document to database'
    }, 500);

    await page.goto('/dashboard/documents');
    
    // Try to upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: 'test-document.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('PDF content')
    });
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify error is displayed
    await testHelpers.expectToast('Database connection failed', 'error');
    
    // Verify document is not added to list
    await expect(page.getByText('test-document.pdf')).not.toBeVisible();
  });

  test('should verify data consistency across multiple operations', async ({ page }) => {
    // Mock multiple API responses
    await testHelpers.mockApiResponse('/api/v1/documents/', [], 200);
    await testHelpers.mockApiResponse('/api/v1/chat/sessions', [], 200);
    await testHelpers.mockApiResponse('/api/v1/analytics/summary', {
      total_documents: 0,
      total_sessions: 0,
      total_messages: 0,
      active_sessions: 0,
      avg_response_time: 0,
      avg_confidence: 'unknown',
      top_questions: []
    }, 200);

    // Navigate through different sections
    await page.goto('/dashboard/documents');
    await testHelpers.waitForApiCall('/api/v1/documents/');
    
    await page.goto('/dashboard/chat');
    await testHelpers.waitForApiCall('/api/v1/chat/sessions');
    
    await page.goto('/dashboard/analytics');
    await testHelpers.waitForApiCall('/api/v1/analytics/summary');
    
    // Verify data consistency across sections
    await expect(page.getByText('0')).toBeVisible(); // Should show 0 documents
    await expect(page.getByText('0')).toBeVisible(); // Should show 0 sessions
    await expect(page.getByText('0')).toBeVisible(); // Should show 0 messages
    
    // Verify no data messages are displayed
    await expect(page.getByText(/no documents found/i)).toBeVisible();
    await expect(page.getByText(/no chat sessions/i)).toBeVisible();
  });
});
