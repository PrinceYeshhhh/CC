import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('Concurrent User and Multi-Session E2E Tests', () => {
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

  test('should handle multiple users accessing the same workspace', async ({ browser }) => {
    // Create multiple browser contexts for different users
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    // Mock authentication for both users
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock shared workspace data
    const sharedDocuments = [
      { id: '1', filename: 'shared-doc1.pdf', status: 'active' },
      { id: '2', filename: 'shared-doc2.pdf', status: 'active' }
    ];
    
    await user1Helpers.mockApiResponse('/api/v1/documents/', sharedDocuments, 200);
    await user2Helpers.mockApiResponse('/api/v1/documents/', sharedDocuments, 200);
    
    // Both users navigate to documents page
    await user1Page.goto('/dashboard/documents');
    await user2Page.goto('/dashboard/documents');
    
    // Verify both users see the same documents
    await expect(user1Page.getByText('shared-doc1.pdf')).toBeVisible();
    await expect(user1Page.getByText('shared-doc2.pdf')).toBeVisible();
    await expect(user2Page.getByText('shared-doc1.pdf')).toBeVisible();
    await expect(user2Page.getByText('shared-doc2.pdf')).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle concurrent document uploads from multiple users', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock upload APIs
    await user1Helpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-user1-123',
      job_id: 'job-user1-456',
      message: 'File uploaded successfully',
      status: 'processing'
    }, 201);
    
    await user2Helpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-user2-123',
      job_id: 'job-user2-456',
      message: 'File uploaded successfully',
      status: 'processing'
    }, 201);
    
    // Both users navigate to documents page
    await user1Page.goto('/dashboard/documents');
    await user2Page.goto('/dashboard/documents');
    
    // Both users upload files simultaneously
    const user1File = new File(['User 1 content'], 'user1-doc.pdf', { type: 'application/pdf' });
    const user2File = new File(['User 2 content'], 'user2-doc.pdf', { type: 'application/pdf' });
    
    await user1Page.locator('input[type="file"]').setInputFiles([user1File]);
    await user2Page.locator('input[type="file"]').setInputFiles([user2File]);
    
    // Wait for both uploads to complete
    await user1Helpers.waitForApiCall('/api/v1/documents/upload');
    await user2Helpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify both files are uploaded
    await expect(user1Page.getByText('user1-doc.pdf')).toBeVisible();
    await expect(user2Page.getByText('user2-doc.pdf')).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle concurrent chat sessions', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock chat APIs
    await user1Helpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-user1-123',
      user_label: 'User 1 Customer'
    }, 201);
    
    await user2Helpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-user2-123',
      user_label: 'User 2 Customer'
    }, 201);
    
    await user1Helpers.mockApiResponse('/api/v1/chat/message', {
      message: 'Hello User 1!',
      message_id: 'msg-user1-123',
      sources: [],
      confidence: 'high'
    }, 200);
    
    await user2Helpers.mockApiResponse('/api/v1/chat/message', {
      message: 'Hello User 2!',
      message_id: 'msg-user2-123',
      sources: [],
      confidence: 'high'
    }, 200);
    
    // Both users navigate to chat page
    await user1Page.goto('/dashboard/chat');
    await user2Page.goto('/dashboard/chat');
    
    // Both users create chat sessions
    await user1Page.getByRole('button', { name: /new chat/i }).click();
    await user2Page.getByRole('button', { name: /new chat/i }).click();
    
    // Both users send messages
    await user1Page.getByPlaceholder(/type your message/i).fill('Hello from User 1');
    await user1Page.getByRole('button', { name: /send/i }).click();
    
    await user2Page.getByPlaceholder(/type your message/i).fill('Hello from User 2');
    await user2Page.getByRole('button', { name: /send/i }).click();
    
    // Wait for both messages to be sent
    await user1Helpers.waitForApiCall('/api/v1/chat/message');
    await user2Helpers.waitForApiCall('/api/v1/chat/message');
    
    // Verify both users see their own messages
    await expect(user1Page.getByText('Hello from User 1')).toBeVisible();
    await expect(user1Page.getByText('Hello User 1!')).toBeVisible();
    
    await expect(user2Page.getByText('Hello from User 2')).toBeVisible();
    await expect(user2Page.getByText('Hello User 2!')).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle workspace isolation between different workspaces', async ({ browser }) => {
    // Create multiple browser contexts for different workspaces
    const workspace1Context = await browser.newContext();
    const workspace2Context = await browser.newContext();
    
    const workspace1Page = await workspace1Context.newPage();
    const workspace2Page = await workspace2Context.newPage();
    
    const workspace1Helpers = new TestHelpers(workspace1Page);
    const workspace2Helpers = new TestHelpers(workspace2Page);
    
    await workspace1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@workspace1.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await workspace2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@workspace2.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock different documents for each workspace
    const workspace1Documents = [
      { id: '1', filename: 'workspace1-doc1.pdf', status: 'active' },
      { id: '2', filename: 'workspace1-doc2.pdf', status: 'active' }
    ];
    
    const workspace2Documents = [
      { id: '3', filename: 'workspace2-doc1.pdf', status: 'active' },
      { id: '4', filename: 'workspace2-doc2.pdf', status: 'active' }
    ];
    
    await workspace1Helpers.mockApiResponse('/api/v1/documents/', workspace1Documents, 200);
    await workspace2Helpers.mockApiResponse('/api/v1/documents/', workspace2Documents, 200);
    
    // Both users navigate to documents page
    await workspace1Page.goto('/dashboard/documents');
    await workspace2Page.goto('/dashboard/documents');
    
    // Verify workspace isolation
    await expect(workspace1Page.getByText('workspace1-doc1.pdf')).toBeVisible();
    await expect(workspace1Page.getByText('workspace1-doc2.pdf')).toBeVisible();
    await expect(workspace1Page.getByText('workspace2-doc1.pdf')).not.toBeVisible();
    await expect(workspace1Page.getByText('workspace2-doc2.pdf')).not.toBeVisible();
    
    await expect(workspace2Page.getByText('workspace2-doc1.pdf')).toBeVisible();
    await expect(workspace2Page.getByText('workspace2-doc2.pdf')).toBeVisible();
    await expect(workspace2Page.getByText('workspace1-doc1.pdf')).not.toBeVisible();
    await expect(workspace2Page.getByText('workspace1-doc2.pdf')).not.toBeVisible();
    
    // Clean up
    await workspace1Context.close();
    await workspace2Context.close();
  });

  test('should handle rate limiting across multiple users', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock rate limiting
    let user1RequestCount = 0;
    let user2RequestCount = 0;
    
    await user1Page.route('**/api/v1/chat/message', async (route) => {
      user1RequestCount++;
      if (user1RequestCount > 5) {
        await route.fulfill({
          status: 429,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Rate limit exceeded',
            message: 'Too many requests. Please try again later.'
          })
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            message: 'Hello User 1!',
            message_id: 'msg-123'
          })
        });
      }
    });
    
    await user2Page.route('**/api/v1/chat/message', async (route) => {
      user2RequestCount++;
      if (user2RequestCount > 5) {
        await route.fulfill({
          status: 429,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Rate limit exceeded',
            message: 'Too many requests. Please try again later.'
          })
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            message: 'Hello User 2!',
            message_id: 'msg-456'
          })
        });
      }
    });
    
    // Both users navigate to chat page
    await user1Page.goto('/dashboard/chat');
    await user2Page.goto('/dashboard/chat');
    
    // Both users send multiple messages to trigger rate limiting
    for (let i = 0; i < 10; i++) {
      await user1Page.getByPlaceholder(/type your message/i).fill(`Message ${i} from User 1`);
      await user1Page.getByRole('button', { name: /send/i }).click();
      
      await user2Page.getByPlaceholder(/type your message/i).fill(`Message ${i} from User 2`);
      await user2Page.getByRole('button', { name: /send/i }).click();
    }
    
    // Verify rate limiting is applied to both users
    await expect(user1Page.getByText(/rate limit exceeded/i)).toBeVisible();
    await expect(user2Page.getByText(/rate limit exceeded/i)).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle session conflicts and resolution', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock session conflict
    await user1Helpers.mockApiError('/api/v1/chat/sessions', {
      detail: 'Session conflict',
      message: 'Another user is already using this session'
    }, 409);
    
    await user2Helpers.mockApiResponse('/api/v1/chat/sessions', {
      session_id: 'session-123',
      user_label: 'User 2 Customer'
    }, 201);
    
    // Both users try to create chat sessions
    await user1Page.goto('/dashboard/chat');
    await user2Page.goto('/dashboard/chat');
    
    await user1Page.getByRole('button', { name: /new chat/i }).click();
    await user2Page.getByRole('button', { name: /new chat/i }).click();
    
    // Verify session conflict is handled
    await expect(user1Page.getByText(/session conflict/i)).toBeVisible();
    await expect(user2Page.getByText('User 2 Customer')).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle data synchronization across multiple users', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock real-time updates
    let updateCount = 0;
    
    await user1Page.addInitScript(() => {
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
            
            // Simulate real-time updates
            setInterval(() => {
              updateCount++;
              (window as any).__updateCount = updateCount;
              
              const update = {
                type: 'document_updated',
                data: {
                  id: '1',
                  filename: 'updated-document.pdf',
                  status: 'active',
                  updated_by: 'User 2',
                  updated_at: new Date().toISOString()
                }
              };
              
              this.onmessage?.({ 
                type: 'message', 
                data: JSON.stringify(update) 
              });
            }, 1000);
          }, 100);
        }
      };
    });
    
    await user2Page.addInitScript(() => {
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
          }, 100);
        }
      };
    });
    
    // Both users navigate to documents page
    await user1Page.goto('/dashboard/documents');
    await user2Page.goto('/dashboard/documents');
    
    // Wait for WebSocket connection
    await user1Page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Wait for real-time updates
    await user1Page.waitForFunction(() => {
      return (window as any).__updateCount >= 3;
    }, { timeout: 10000 });
    
    // Verify real-time updates are received
    await expect(user1Page.getByText(/updated by user 2/i)).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle resource contention between multiple users', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock resource contention
    let resourceLocked = false;
    
    await user1Page.route('**/api/v1/documents/1', async (route) => {
      if (route.request().method() === 'DELETE') {
        if (!resourceLocked) {
          resourceLocked = true;
          await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify({
              message: 'Document deleted successfully'
            })
          });
        } else {
          await route.fulfill({
            status: 423,
            contentType: 'application/json',
            body: JSON.stringify({
              detail: 'Resource is locked',
              message: 'Another user is currently using this resource'
            })
          });
        }
      }
    });
    
    await user2Page.route('**/api/v1/documents/1', async (route) => {
      if (route.request().method() === 'DELETE') {
        if (!resourceLocked) {
          resourceLocked = true;
          await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify({
              message: 'Document deleted successfully'
            })
          });
        } else {
          await route.fulfill({
            status: 423,
            contentType: 'application/json',
            body: JSON.stringify({
              detail: 'Resource is locked',
              message: 'Another user is currently using this resource'
            })
          });
        }
      }
    });
    
    // Both users navigate to documents page
    await user1Page.goto('/dashboard/documents');
    await user2Page.goto('/dashboard/documents');
    
    // Both users try to delete the same document
    await user1Page.getByRole('button', { name: /delete/i }).first().click();
    await user2Page.getByRole('button', { name: /delete/i }).first().click();
    
    // Verify resource contention is handled
    await expect(user1Page.getByText(/document deleted successfully/i)).toBeVisible();
    await expect(user2Page.getByText(/resource is locked/i)).toBeVisible();
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });

  test('should handle concurrent analytics updates', async ({ browser }) => {
    // Create multiple browser contexts
    const user1Context = await browser.newContext();
    const user2Context = await browser.newContext();
    
    const user1Page = await user1Context.newPage();
    const user2Page = await user2Context.newPage();
    
    const user1Helpers = new TestHelpers(user1Page);
    const user2Helpers = new TestHelpers(user2Page);
    
    await user1Helpers.mockAuth({
      id: '1',
      username: 'user1',
      email: 'user1@example.com',
      full_name: 'User 1',
      email_verified: true
    });
    
    await user2Helpers.mockAuth({
      id: '2',
      username: 'user2',
      email: 'user2@example.com',
      full_name: 'User 2',
      email_verified: true
    });
    
    // Mock analytics data
    const analyticsData = {
      total_documents: 100,
      total_sessions: 50,
      total_messages: 200,
      active_sessions: 5,
      avg_response_time: 1.2,
      avg_confidence: 'high',
      top_questions: []
    };
    
    await user1Helpers.mockApiResponse('/api/v1/analytics/summary', analyticsData, 200);
    await user2Helpers.mockApiResponse('/api/v1/analytics/summary', analyticsData, 200);
    
    // Both users navigate to analytics page
    await user1Page.goto('/dashboard/analytics');
    await user2Page.goto('/dashboard/analytics');
    
    // Verify both users see the same analytics data
    await expect(user1Page.getByText('100')).toBeVisible(); // Total documents
    await expect(user1Page.getByText('50')).toBeVisible(); // Total sessions
    await expect(user2Page.getByText('100')).toBeVisible(); // Total documents
    await expect(user2Page.getByText('50')).toBeVisible(); // Total sessions
    
    // Clean up
    await user1Context.close();
    await user2Context.close();
  });
});
