import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('WebSocket Integration E2E Tests', () => {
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

  test('should establish WebSocket connection on chat page load', async ({ page }) => {
    // Mock WebSocket connection
    const mockWebSocket = {
      readyState: WebSocket.OPEN,
      send: test.fn(),
      close: test.fn(),
      addEventListener: test.fn(),
      removeEventListener: test.fn()
    };

    // Mock WebSocket constructor
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.OPEN;
          this.send = test.fn();
          this.close = test.fn();
          this.addEventListener = test.fn();
          this.removeEventListener = test.fn();
          
          // Simulate connection established
          setTimeout(() => {
            this.onopen?.({ type: 'open' });
          }, 100);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for WebSocket connection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Verify WebSocket connection is established
    const isConnected = await page.evaluate(() => {
      return (window as any).__websocketConnected === true;
    });
    expect(isConnected).toBe(true);
  });

  test('should send chat messages via WebSocket', async ({ page }) => {
    let messageSent = false;
    let sentMessage = '';

    // Mock WebSocket with message tracking
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.OPEN;
          this.send = (data: string) => {
            messageSent = true;
            sentMessage = data;
            // Simulate message acknowledgment
            setTimeout(() => {
              this.onmessage?.({ 
                type: 'message', 
                data: JSON.stringify({ 
                  type: 'message_ack', 
                  message_id: 'msg_123',
                  status: 'received'
                }) 
              });
            }, 100);
          };
          this.close = test.fn();
          this.addEventListener = test.fn();
          this.removeEventListener = test.fn();
          
          setTimeout(() => {
            this.onopen?.({ type: 'open' });
            (window as any).__websocketConnected = true;
          }, 100);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for WebSocket connection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Send a chat message
    await page.getByPlaceholder(/type your message/i).fill('Hello, WebSocket!');
    await page.getByRole('button', { name: /send/i }).click();
    
    // Wait for message to be sent
    await page.waitForFunction(() => messageSent, { timeout: 5000 });
    
    // Verify message was sent via WebSocket
    expect(messageSent).toBe(true);
    expect(sentMessage).toContain('Hello, WebSocket!');
  });

  test('should receive real-time chat messages via WebSocket', async ({ page }) => {
    let messageReceived = false;
    let receivedMessage = '';

    // Mock WebSocket with message receiving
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
            
            // Simulate receiving a message after 1 second
            setTimeout(() => {
              const message = {
                type: 'chat_message',
                message_id: 'msg_456',
                content: 'Hello from WebSocket!',
                sender: 'assistant',
                timestamp: new Date().toISOString()
              };
              this.onmessage?.({ 
                type: 'message', 
                data: JSON.stringify(message) 
              });
              messageReceived = true;
              receivedMessage = message.content;
            }, 1000);
          }, 100);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for WebSocket connection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Wait for message to be received
    await page.waitForFunction(() => messageReceived, { timeout: 5000 });
    
    // Verify message is displayed in chat
    await expect(page.getByText('Hello from WebSocket!')).toBeVisible();
    
    // Verify message was received via WebSocket
    expect(messageReceived).toBe(true);
    expect(receivedMessage).toBe('Hello from WebSocket!');
  });

  test('should handle WebSocket connection errors', async ({ page }) => {
    let connectionError = false;

    // Mock WebSocket with connection error
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.CLOSED;
          this.send = test.fn();
          this.close = test.fn();
          this.addEventListener = (event: string, callback: Function) => {
            if (event === 'error') {
              this.onerror = callback;
            }
          };
          this.removeEventListener = test.fn();
          
          // Simulate connection error
          setTimeout(() => {
            this.onerror?.({ type: 'error' });
            connectionError = true;
            (window as any).__websocketError = true;
          }, 100);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for WebSocket error
    await page.waitForFunction(() => {
      return (window as any).__websocketError === true;
    }, { timeout: 5000 });
    
    // Verify error message is displayed
    await expect(page.getByText(/connection failed/i)).toBeVisible();
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry connection/i })).toBeVisible();
    
    // Verify connection error was handled
    expect(connectionError).toBe(true);
  });

  test('should handle WebSocket reconnection', async ({ page }) => {
    let reconnectionAttempted = false;
    let reconnectionSuccessful = false;

    // Mock WebSocket with reconnection logic
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.CLOSED;
          this.send = test.fn();
          this.close = test.fn();
          this.addEventListener = (event: string, callback: Function) => {
            if (event === 'open') {
              this.onopen = callback;
            } else if (event === 'error') {
              this.onerror = callback;
            }
          };
          this.removeEventListener = test.fn();
          
          // Simulate initial connection failure
          setTimeout(() => {
            this.onerror?.({ type: 'error' });
            (window as any).__websocketError = true;
            
            // Simulate reconnection attempt after 2 seconds
            setTimeout(() => {
              reconnectionAttempted = true;
              this.readyState = WebSocket.OPEN;
              this.onopen?.({ type: 'open' });
              reconnectionSuccessful = true;
              (window as any).__websocketConnected = true;
            }, 2000);
          }, 100);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for initial connection error
    await page.waitForFunction(() => {
      return (window as any).__websocketError === true;
    }, { timeout: 5000 });
    
    // Wait for reconnection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 10000 });
    
    // Verify reconnection was attempted and successful
    expect(reconnectionAttempted).toBe(true);
    expect(reconnectionSuccessful).toBe(true);
    
    // Verify connection status is displayed
    await expect(page.getByText(/connected/i)).toBeVisible();
  });

  test('should handle WebSocket message acknowledgments', async ({ page }) => {
    let messageAcknowledged = false;
    let acknowledgmentData = '';

    // Mock WebSocket with message acknowledgment
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.OPEN;
          this.send = (data: string) => {
            // Simulate message acknowledgment
            setTimeout(() => {
              const ack = {
                type: 'message_ack',
                message_id: 'msg_123',
                status: 'delivered',
                timestamp: new Date().toISOString()
              };
              this.onmessage?.({ 
                type: 'message', 
                data: JSON.stringify(ack) 
              });
              messageAcknowledged = true;
              acknowledgmentData = JSON.stringify(ack);
            }, 100);
          };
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

    await page.goto('/dashboard/chat');
    
    // Wait for WebSocket connection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Send a message
    await page.getByPlaceholder(/type your message/i).fill('Test message');
    await page.getByRole('button', { name: /send/i }).click();
    
    // Wait for acknowledgment
    await page.waitForFunction(() => messageAcknowledged, { timeout: 5000 });
    
    // Verify acknowledgment was received
    expect(messageAcknowledged).toBe(true);
    expect(acknowledgmentData).toContain('message_ack');
    expect(acknowledgmentData).toContain('delivered');
  });

  test('should handle WebSocket typing indicators', async ({ page }) => {
    let typingIndicatorReceived = false;
    let typingData = '';

    // Mock WebSocket with typing indicators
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
            
            // Simulate typing indicator after 1 second
            setTimeout(() => {
              const typing = {
                type: 'typing_indicator',
                user_id: 'assistant',
                is_typing: true,
                timestamp: new Date().toISOString()
              };
              this.onmessage?.({ 
                type: 'message', 
                data: JSON.stringify(typing) 
              });
              typingIndicatorReceived = true;
              typingData = JSON.stringify(typing);
            }, 1000);
          }, 100);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for WebSocket connection
    await page.waitForFunction(() => {
      return (window as any).__websocketConnected === true;
    }, { timeout: 5000 });
    
    // Wait for typing indicator
    await page.waitForFunction(() => typingIndicatorReceived, { timeout: 5000 });
    
    // Verify typing indicator is displayed
    await expect(page.getByText(/typing/i)).toBeVisible();
    
    // Verify typing indicator was received
    expect(typingIndicatorReceived).toBe(true);
    expect(typingData).toContain('typing_indicator');
  });

  test('should handle WebSocket connection timeout', async ({ page }) => {
    let connectionTimeout = false;

    // Mock WebSocket with connection timeout
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.CONNECTING;
          this.send = test.fn();
          this.close = test.fn();
          this.addEventListener = (event: string, callback: Function) => {
            if (event === 'error') {
              this.onerror = callback;
            }
          };
          this.removeEventListener = test.fn();
          
          // Simulate connection timeout after 5 seconds
          setTimeout(() => {
            this.onerror?.({ type: 'error', code: 'TIMEOUT' });
            connectionTimeout = true;
            (window as any).__websocketTimeout = true;
          }, 5000);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for connection timeout
    await page.waitForFunction(() => {
      return (window as any).__websocketTimeout === true;
    }, { timeout: 10000 });
    
    // Verify timeout message is displayed
    await expect(page.getByText(/connection timeout/i)).toBeVisible();
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry connection/i })).toBeVisible();
    
    // Verify connection timeout was handled
    expect(connectionTimeout).toBe(true);
  });

  test('should handle WebSocket message queuing during disconnection', async ({ page }) => {
    let messageQueued = false;
    let queuedMessage = '';

    // Mock WebSocket with message queuing
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.CLOSED;
          this.send = (data: string) => {
            // Simulate message queuing when disconnected
            messageQueued = true;
            queuedMessage = data;
            (window as any).__messageQueued = true;
          };
          this.close = test.fn();
          this.addEventListener = test.fn();
          this.removeEventListener = test.fn();
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Send a message while disconnected
    await page.getByPlaceholder(/type your message/i).fill('Queued message');
    await page.getByRole('button', { name: /send/i }).click();
    
    // Wait for message to be queued
    await page.waitForFunction(() => {
      return (window as any).__messageQueued === true;
    }, { timeout: 5000 });
    
    // Verify message was queued
    expect(messageQueued).toBe(true);
    expect(queuedMessage).toContain('Queued message');
    
    // Verify queued message indicator is displayed
    await expect(page.getByText(/message queued/i)).toBeVisible();
  });

  test('should handle WebSocket connection status updates', async ({ page }) => {
    let statusUpdates = [];

    // Mock WebSocket with status updates
    await page.addInitScript(() => {
      (window as any).WebSocket = class MockWebSocket {
        constructor(url: string) {
          this.url = url;
          this.readyState = WebSocket.CONNECTING;
          this.send = test.fn();
          this.close = test.fn();
          this.addEventListener = (event: string, callback: Function) => {
            if (event === 'open') {
              this.onopen = callback;
            } else if (event === 'close') {
              this.onclose = callback;
            }
          };
          this.removeEventListener = test.fn();
          
          // Simulate connection status changes
          setTimeout(() => {
            this.readyState = WebSocket.OPEN;
            this.onopen?.({ type: 'open' });
            statusUpdates.push('connected');
            (window as any).__statusUpdates = statusUpdates;
          }, 1000);
          
          setTimeout(() => {
            this.readyState = WebSocket.CLOSED;
            this.onclose?.({ type: 'close' });
            statusUpdates.push('disconnected');
            (window as any).__statusUpdates = statusUpdates;
          }, 3000);
        }
      };
    });

    await page.goto('/dashboard/chat');
    
    // Wait for connection
    await page.waitForFunction(() => {
      return (window as any).__statusUpdates?.includes('connected');
    }, { timeout: 5000 });
    
    // Wait for disconnection
    await page.waitForFunction(() => {
      return (window as any).__statusUpdates?.includes('disconnected');
    }, { timeout: 10000 });
    
    // Verify status updates were received
    const updates = await page.evaluate(() => (window as any).__statusUpdates);
    expect(updates).toContain('connected');
    expect(updates).toContain('disconnected');
    
    // Verify status indicators are displayed
    await expect(page.getByText(/connected/i)).toBeVisible();
    await expect(page.getByText(/disconnected/i)).toBeVisible();
  });
});
