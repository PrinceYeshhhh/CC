import { Page, expect } from '@playwright/test';
import { RealisticMocks } from './realistic-mocks';

export class TestHelpers {
  private realisticMocks: RealisticMocks;

  constructor(private page: Page) {
    this.realisticMocks = new RealisticMocks(page);
  }

  /**
   * Mock authentication for tests with realistic data
   */
  async mockAuth(user: {
    id: string;
    username: string;
    email: string;
    full_name: string;
    email_verified?: boolean;
  } = {}) {
    const realisticUser = this.realisticMocks.generateUserData(user);
    
    await this.page.addInitScript((user) => {
      localStorage.setItem('auth_token', 'mock-token');
      localStorage.setItem('user', JSON.stringify(user));
    }, realisticUser);

    await this.page.route('**/api/auth/me', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(realisticUser)
      });
    });
  }

  /**
   * Mock API response with realistic data
   */
  async mockApiResponse(url: string, response: any, status = 200) {
    const realisticResponse = this.realisticMocks.generateAPIResponse(response, status);
    
    await this.page.route(`**${url}`, async route => {
      await route.fulfill(realisticResponse);
    });
  }

  /**
   * Wait for loading to complete
   */
  async waitForLoading() {
    await this.page.waitForLoadState('networkidle');
    // Wait for any loading spinners to disappear
    await this.page.waitForFunction(() => {
      const spinners = document.querySelectorAll('[data-testid="loading"], .animate-spin');
      return spinners.length === 0;
    }, { timeout: 10000 });
  }

  /**
   * Take screenshot for debugging
   */
  async takeScreenshot(name: string) {
    await this.page.screenshot({ 
      path: `test-results/screenshots/${name}.png`,
      fullPage: true 
    });
  }

  /**
   * Check if element is visible and clickable
   */
  async expectElementToBeClickable(selector: string) {
    const element = this.page.locator(selector);
    await expect(element).toBeVisible();
    await expect(element).toBeEnabled();
  }

  /**
   * Fill form field with validation
   */
  async fillFormField(label: string, value: string) {
    const field = this.page.getByLabel(label);
    await field.clear();
    await field.fill(value);
    await expect(field).toHaveValue(value);
  }

  /**
   * Submit form and wait for response
   */
  async submitForm(buttonText: string) {
    const submitButton = this.page.getByRole('button', { name: buttonText });
    await submitButton.click();
    await this.waitForLoading();
  }

  /**
   * Check for toast notifications
   */
  async expectToast(message: string, type: 'success' | 'error' | 'info' = 'success') {
    const toast = this.page.locator(`[data-testid="toast-${type}"]`);
    await expect(toast).toBeVisible();
    await expect(toast).toContainText(message);
  }

  /**
   * Mock file upload
   */
  async mockFileUpload(fileName: string, fileContent: string) {
    await this.page.route('**/api/documents/upload', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          document_id: 'mock-id',
          job_id: 'mock-job-id',
          message: 'File uploaded successfully'
        })
      });
    });
  }

  /**
   * Check responsive design
   */
  async checkResponsive(viewport: { width: number; height: number }) {
    await this.page.setViewportSize(viewport);
    await this.page.reload();
    await this.waitForLoading();
  }

  /**
   * Wait for API call to complete
   */
  async waitForApiCall(url: string) {
    await this.page.waitForResponse(response => 
      response.url().includes(url) && response.status() === 200
    );
  }

  /**
   * Mock error response with realistic data
   */
  async mockApiError(url: string, error: { detail: string; message?: string }, status = 400) {
    const realisticError = this.realisticMocks.generateErrorResponse('server_error', error);
    const realisticResponse = this.realisticMocks.generateAPIResponse(realisticError, status);
    
    await this.page.route(`**${url}`, async route => {
      await route.fulfill(realisticResponse);
    });
  }
}
