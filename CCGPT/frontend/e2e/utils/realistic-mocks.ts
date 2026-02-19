import { Page } from '@playwright/test';

export class RealisticMocks {
  constructor(private page: Page) {}

  /**
   * Generate realistic user data
   */
  generateUserData(overrides: Partial<any> = {}) {
    const baseUser = {
      id: this.generateUUID(),
      username: this.generateUsername(),
      email: this.generateEmail(),
      full_name: this.generateFullName(),
      email_verified: true,
      created_at: this.generateISODate(),
      last_login: this.generateISODate(),
      workspace_id: this.generateUUID(),
      subscription: {
        tier: 'pro',
        status: 'active',
        current_period_end: this.generateFutureDate(),
        cancel_at_period_end: false
      }
    };
    
    return { ...baseUser, ...overrides };
  }

  /**
   * Generate realistic document data
   */
  generateDocumentData(overrides: Partial<any> = {}) {
    const baseDocument = {
      id: this.generateUUID(),
      filename: this.generateFilename(),
      original_filename: this.generateFilename(),
      status: this.randomChoice(['active', 'processing', 'error', 'archived']),
      content_type: this.randomChoice([
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain',
        'text/markdown'
      ]),
      size: this.generateFileSize(),
      path: this.generateFilePath(),
      created_at: this.generateISODate(),
      updated_at: this.generateISODate(),
      user_id: this.generateUUID(),
      workspace_id: this.generateUUID(),
      processing_status: this.randomChoice(['pending', 'processing', 'completed', 'failed']),
      chunk_count: this.generateChunkCount(),
      error_message: null
    };
    
    return { ...baseDocument, ...overrides };
  }

  /**
   * Generate realistic chat session data
   */
  generateChatSessionData(overrides: Partial<any> = {}) {
    const baseSession = {
      id: this.generateUUID(),
      session_id: this.generateSessionId(),
      user_id: this.generateUUID(),
      workspace_id: this.generateUUID(),
      user_label: this.generateUserLabel(),
      is_active: this.randomChoice([true, false]),
      created_at: this.generateISODate(),
      updated_at: this.generateISODate(),
      message_count: this.generateMessageCount(),
      last_message_at: this.generateISODate(),
      tags: this.generateTags(),
      metadata: {
        source: this.randomChoice(['web', 'mobile', 'api', 'widget']),
        user_agent: this.generateUserAgent(),
        ip_address: this.generateIPAddress()
      }
    };
    
    return { ...baseSession, ...overrides };
  }

  /**
   * Generate realistic chat message data
   */
  generateChatMessageData(overrides: Partial<any> = {}) {
    const baseMessage = {
      id: this.generateUUID(),
      session_id: this.generateUUID(),
      role: this.randomChoice(['user', 'assistant', 'system']),
      content: this.generateMessageContent(),
      created_at: this.generateISODate(),
      response_time_ms: this.generateResponseTime(),
      confidence_score: this.randomChoice(['high', 'medium', 'low']),
      sources_used: this.generateSources(),
      is_flagged: false,
      flag_reason: null,
      metadata: {
        model: 'gpt-4',
        temperature: 0.7,
        max_tokens: 1000,
        tokens_used: this.generateTokenCount()
      }
    };
    
    return { ...baseMessage, ...overrides };
  }

  /**
   * Generate realistic analytics data
   */
  generateAnalyticsData(overrides: Partial<any> = {}) {
    const baseAnalytics = {
      total_documents: this.generateDocumentCount(),
      total_sessions: this.generateSessionCount(),
      total_messages: this.generateMessageCount(),
      active_sessions: this.generateActiveSessionCount(),
      avg_response_time: this.generateResponseTime() / 1000,
      avg_confidence: this.randomChoice(['high', 'medium', 'low']),
      top_questions: this.generateTopQuestions(),
      daily_usage: this.generateDailyUsage(),
      hourly_usage: this.generateHourlyUsage(),
      user_satisfaction: this.generateSatisfactionScore(),
      error_rate: this.generateErrorRate(),
      performance_metrics: {
        p95_response_time: this.generateResponseTime() / 1000,
        p99_response_time: this.generateResponseTime() / 1000,
        throughput: this.generateThroughput(),
        error_count: this.generateErrorCount()
      }
    };
    
    return { ...baseAnalytics, ...overrides };
  }

  /**
   * Generate realistic billing data
   */
  generateBillingData(overrides: Partial<any> = {}) {
    const baseBilling = {
      plan: this.randomChoice(['free', 'pro', 'enterprise']),
      status: this.randomChoice(['active', 'inactive', 'cancelled', 'past_due']),
      current_period_start: this.generateISODate(),
      current_period_end: this.generateFutureDate(),
      cancel_at_period_end: false,
      usage: {
        queries_used: this.generateQueryUsage(),
        queries_limit: this.generateQueryLimit(),
        documents_used: this.generateDocumentUsage(),
        documents_limit: this.generateDocumentLimit(),
        storage_used: this.generateStorageUsage(),
        storage_limit: this.generateStorageLimit()
      },
      billing_portal_url: this.generateBillingPortalUrl(),
      payment_method: {
        id: this.generateUUID(),
        type: 'card',
        card: {
          brand: this.randomChoice(['visa', 'mastercard', 'amex']),
          last4: this.generateLast4(),
          exp_month: this.generateExpMonth(),
          exp_year: this.generateExpYear()
        }
      },
      invoices: this.generateInvoices()
    };
    
    return { ...baseBilling, ...overrides };
  }

  /**
   * Generate realistic embed widget data
   */
  generateEmbedWidgetData(overrides: Partial<any> = {}) {
    const baseWidget = {
      id: this.generateUUID(),
      workspace_id: this.generateUUID(),
      user_id: this.generateUUID(),
      code_name: this.generateWidgetName(),
      client_api_key: this.generateAPIKey(),
      is_active: true,
      default_config: {
        theme: {
          primary: this.generateColor(),
          secondary: this.generateColor(),
          text: this.generateColor()
        },
        position: this.randomChoice(['bottom-right', 'bottom-left', 'top-right', 'top-left']),
        size: this.randomChoice(['small', 'medium', 'large']),
        welcome_message: this.generateWelcomeMessage()
      },
      usage_count: this.generateUsageCount(),
      last_used: this.generateISODate(),
      created_at: this.generateISODate(),
      expires_at: this.generateFutureDate(),
      allowed_origins: this.generateAllowedOrigins()
    };
    
    return { ...baseWidget, ...overrides };
  }

  /**
   * Generate realistic error responses
   */
  generateErrorResponse(type: string, overrides: Partial<any> = {}) {
    const errorTypes = {
      validation: {
        detail: 'Validation error',
        message: 'The request data is invalid',
        errors: [
          { field: 'email', message: 'Invalid email format' },
          { field: 'password', message: 'Password must be at least 8 characters' }
        ]
      },
      authentication: {
        detail: 'Authentication failed',
        message: 'Invalid credentials or token expired'
      },
      authorization: {
        detail: 'Access denied',
        message: 'You do not have permission to perform this action'
      },
      not_found: {
        detail: 'Resource not found',
        message: 'The requested resource does not exist'
      },
      rate_limit: {
        detail: 'Rate limit exceeded',
        message: 'Too many requests. Please try again later.',
        retry_after: 60
      },
      server_error: {
        detail: 'Internal server error',
        message: 'Something went wrong on our end'
      },
      service_unavailable: {
        detail: 'Service temporarily unavailable',
        message: 'The service is currently down for maintenance'
      }
    };
    
    return { ...errorTypes[type as keyof typeof errorTypes], ...overrides };
  }

  /**
   * Generate realistic API response with proper headers
   */
  generateAPIResponse(data: any, status: number = 200, headers: Record<string, string> = {}) {
    const defaultHeaders = {
      'Content-Type': 'application/json',
      'X-Request-ID': this.generateUUID(),
      'X-Response-Time': `${this.generateResponseTime()}ms`,
      'X-Rate-Limit-Limit': '1000',
      'X-Rate-Limit-Remaining': '999',
      'X-Rate-Limit-Reset': this.generateFutureTimestamp().toString()
    };
    
    return {
      status,
      contentType: 'application/json',
      body: JSON.stringify(data),
      headers: { ...defaultHeaders, ...headers }
    };
  }

  /**
   * Generate realistic WebSocket message
   */
  generateWebSocketMessage(type: string, data: any = {}) {
    const messageTypes = {
      chat_message: {
        type: 'chat_message',
        message_id: this.generateUUID(),
        content: this.generateMessageContent(),
        sender: 'assistant',
        timestamp: this.generateISODate(),
        confidence: this.randomChoice(['high', 'medium', 'low']),
        sources: this.generateSources()
      },
      typing_indicator: {
        type: 'typing_indicator',
        user_id: this.generateUUID(),
        is_typing: true,
        timestamp: this.generateISODate()
      },
      status_update: {
        type: 'status_update',
        data: {
          active_sessions: this.generateActiveSessionCount(),
          total_messages: this.generateMessageCount(),
          timestamp: this.generateISODate()
        }
      },
      error: {
        type: 'error',
        error: {
          code: 'WEBSOCKET_ERROR',
          message: 'WebSocket connection error',
          timestamp: this.generateISODate()
        }
      }
    };
    
    return { ...messageTypes[type as keyof typeof messageTypes], ...data };
  }

  // Helper methods for generating realistic data
  private generateUUID(): string {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
      const r = Math.random() * 16 | 0;
      const v = c === 'x' ? r : (r & 0x3 | 0x8);
      return v.toString(16);
    });
  }

  private generateUsername(): string {
    const adjectives = ['cool', 'smart', 'happy', 'bright', 'quick', 'wise', 'bold', 'calm'];
    const nouns = ['user', 'admin', 'manager', 'developer', 'tester', 'analyst', 'designer', 'engineer'];
    return `${this.randomChoice(adjectives)}_${this.randomChoice(nouns)}_${Math.floor(Math.random() * 1000)}`;
  }

  private generateEmail(): string {
    const domains = ['example.com', 'test.com', 'demo.org', 'sample.net'];
    return `${this.generateUsername()}@${this.randomChoice(domains)}`;
  }

  private generateFullName(): string {
    const firstNames = ['John', 'Jane', 'Mike', 'Sarah', 'David', 'Lisa', 'Chris', 'Amy'];
    const lastNames = ['Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller', 'Davis'];
    return `${this.randomChoice(firstNames)} ${this.randomChoice(lastNames)}`;
  }

  private generateFilename(): string {
    const names = ['document', 'report', 'manual', 'guide', 'tutorial', 'reference', 'specification'];
    const extensions = ['pdf', 'docx', 'txt', 'md', 'html'];
    return `${this.randomChoice(names)}_${Math.floor(Math.random() * 1000)}.${this.randomChoice(extensions)}`;
  }

  private generateFileSize(): number {
    return Math.floor(Math.random() * 10 * 1024 * 1024) + 1024; // 1KB to 10MB
  }

  private generateFilePath(): string {
    return `/uploads/${this.generateUUID()}/${this.generateFilename()}`;
  }

  private generateISODate(): string {
    const date = new Date();
    date.setDate(date.getDate() - Math.floor(Math.random() * 30));
    return date.toISOString();
  }

  private generateFutureDate(): string {
    const date = new Date();
    date.setDate(date.getDate() + Math.floor(Math.random() * 365));
    return date.toISOString();
  }

  private generateFutureTimestamp(): number {
    return Math.floor(Date.now() / 1000) + Math.floor(Math.random() * 86400);
  }

  private generateSessionId(): string {
    return `session_${Math.random().toString(36).substr(2, 9)}`;
  }

  private generateUserLabel(): string {
    const labels = ['Customer', 'User', 'Client', 'Guest', 'Visitor', 'Member', 'Subscriber'];
    return `${this.randomChoice(labels)} ${Math.floor(Math.random() * 1000)}`;
  }

  private generateMessageContent(): string {
    const messages = [
      'Hello! How can I help you today?',
      'I need assistance with my account',
      'What are your business hours?',
      'How do I reset my password?',
      'Can you help me with billing?',
      'I have a technical question',
      'What features are available?',
      'How do I contact support?'
    ];
    return this.randomChoice(messages);
  }

  private generateResponseTime(): number {
    return Math.floor(Math.random() * 3000) + 500; // 500ms to 3500ms
  }

  private generateSources(): string[] {
    const sources = ['document1.pdf', 'manual.docx', 'faq.txt', 'guide.md'];
    return sources.slice(0, Math.floor(Math.random() * 3) + 1);
  }

  private generateTokenCount(): number {
    return Math.floor(Math.random() * 1000) + 100;
  }

  private generateDocumentCount(): number {
    return Math.floor(Math.random() * 1000) + 10;
  }

  private generateSessionCount(): number {
    return Math.floor(Math.random() * 500) + 5;
  }

  private generateMessageCount(): number {
    return Math.floor(Math.random() * 10000) + 100;
  }

  private generateActiveSessionCount(): number {
    return Math.floor(Math.random() * 50) + 1;
  }

  private generateTopQuestions(): any[] {
    const questions = [
      'How do I reset my password?',
      'What are your business hours?',
      'How do I contact support?',
      'What features are available?',
      'How do I upgrade my plan?',
      'How do I cancel my subscription?',
      'What is your refund policy?',
      'How do I download my data?'
    ];
    
    return questions.slice(0, 5).map((question, index) => ({
      question,
      count: Math.floor(Math.random() * 100) + 10
    }));
  }

  private generateDailyUsage(): any[] {
    const days = 30;
    const usage = [];
    
    for (let i = 0; i < days; i++) {
      const date = new Date();
      date.setDate(date.getDate() - i);
      usage.push({
        date: date.toISOString().split('T')[0],
        queries: Math.floor(Math.random() * 100) + 10,
        sessions: Math.floor(Math.random() * 50) + 5,
        messages: Math.floor(Math.random() * 200) + 20
      });
    }
    
    return usage.reverse();
  }

  private generateHourlyUsage(): any[] {
    const hours = 24;
    const usage = [];
    
    for (let i = 0; i < hours; i++) {
      usage.push({
        hour: i,
        queries: Math.floor(Math.random() * 20) + 1,
        sessions: Math.floor(Math.random() * 10) + 1,
        messages: Math.floor(Math.random() * 50) + 5
      });
    }
    
    return usage;
  }

  private generateSatisfactionScore(): number {
    return Math.floor(Math.random() * 20) + 80; // 80-100%
  }

  private generateErrorRate(): number {
    return Math.random() * 5; // 0-5%
  }

  private generateThroughput(): number {
    return Math.floor(Math.random() * 1000) + 100; // 100-1100 requests/min
  }

  private generateErrorCount(): number {
    return Math.floor(Math.random() * 50) + 1;
  }

  private generateQueryUsage(): number {
    return Math.floor(Math.random() * 500) + 50;
  }

  private generateQueryLimit(): number {
    return Math.floor(Math.random() * 2000) + 1000;
  }

  private generateDocumentUsage(): number {
    return Math.floor(Math.random() * 50) + 5;
  }

  private generateDocumentLimit(): number {
    return Math.floor(Math.random() * 200) + 100;
  }

  private generateStorageUsage(): number {
    return Math.floor(Math.random() * 1000000000) + 100000000; // 100MB to 1GB
  }

  private generateStorageLimit(): number {
    return Math.floor(Math.random() * 10000000000) + 1000000000; // 1GB to 10GB
  }

  private generateBillingPortalUrl(): string {
    return `https://billing.stripe.com/p/login/${this.generateUUID()}`;
  }

  private generateLast4(): string {
    return Math.floor(Math.random() * 10000).toString().padStart(4, '0');
  }

  private generateExpMonth(): number {
    return Math.floor(Math.random() * 12) + 1;
  }

  private generateExpYear(): number {
    return new Date().getFullYear() + Math.floor(Math.random() * 5) + 1;
  }

  private generateInvoices(): any[] {
    const invoices = [];
    for (let i = 0; i < 5; i++) {
      invoices.push({
        id: this.generateUUID(),
        amount: Math.floor(Math.random() * 1000) + 100,
        currency: 'usd',
        status: this.randomChoice(['paid', 'pending', 'failed']),
        created_at: this.generateISODate(),
        due_date: this.generateFutureDate()
      });
    }
    return invoices;
  }

  private generateWidgetName(): string {
    const names = ['Support Widget', 'Help Chat', 'Customer Care', 'Live Chat', 'AI Assistant'];
    return `${this.randomChoice(names)} ${Math.floor(Math.random() * 100)}`;
  }

  private generateAPIKey(): string {
    return `ccgpt_${Math.random().toString(36).substr(2, 32)}`;
  }

  private generateColor(): string {
    const colors = ['#4f46e5', '#059669', '#dc2626', '#ea580c', '#7c3aed', '#0891b2'];
    return this.randomChoice(colors);
  }

  private generateWelcomeMessage(): string {
    const messages = [
      'Hi there! How can I help you today?',
      'Hello! I\'m here to assist you.',
      'Welcome! What can I do for you?',
      'Hi! Need any help?',
      'Hello! How may I assist you?'
    ];
    return this.randomChoice(messages);
  }

  private generateUsageCount(): number {
    return Math.floor(Math.random() * 1000) + 1;
  }

  private generateAllowedOrigins(): string {
    const origins = ['https://example.com', 'https://test.com', 'https://demo.org'];
    return origins.join(',');
  }

  private generateChunkCount(): number {
    return Math.floor(Math.random() * 100) + 1;
  }

  private generateTags(): string[] {
    const tags = ['urgent', 'billing', 'technical', 'general', 'feature-request', 'bug-report'];
    return tags.slice(0, Math.floor(Math.random() * 3) + 1);
  }

  private generateUserAgent(): string {
    const userAgents = [
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
      'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
      'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
    ];
    return this.randomChoice(userAgents);
  }

  private generateIPAddress(): string {
    return `${Math.floor(Math.random() * 255)}.${Math.floor(Math.random() * 255)}.${Math.floor(Math.random() * 255)}.${Math.floor(Math.random() * 255)}`;
  }

  private randomChoice<T>(array: T[]): T {
    return array[Math.floor(Math.random() * array.length)];
  }
}
