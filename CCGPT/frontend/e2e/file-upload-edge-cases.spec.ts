import { test, expect } from '@playwright/test';
import { TestHelpers } from './utils/test-helpers';

test.describe('File Upload Edge Cases E2E Tests', () => {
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

  test('should handle large file uploads (10MB+)', async ({ page }) => {
    // Mock large file upload response
    await testHelpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-large-123',
      job_id: 'job-large-456',
      message: 'Large file uploaded successfully',
      status: 'processing',
      estimated_processing_time: '5-10 minutes'
    }, 201);

    // Mock progress updates
    await testHelpers.mockApiResponse('/api/v1/documents/upload/progress', {
      job_id: 'job-large-456',
      progress: 50,
      status: 'processing',
      message: 'Processing large file...'
    }, 200);

    await page.goto('/dashboard/documents');
    
    // Create a large file (10MB)
    const largeFileContent = 'A'.repeat(10 * 1024 * 1024); // 10MB of 'A's
    const largeFile = new File([largeFileContent], 'large-document.pdf', {
      type: 'application/pdf'
    });
    
    // Upload large file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([largeFile]);
    
    // Wait for upload to start
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify large file warning is displayed
    await expect(page.getByText(/large file detected/i)).toBeVisible();
    await expect(page.getByText(/estimated processing time/i)).toBeVisible();
    
    // Verify progress indicator is shown
    await expect(page.getByRole('progressbar')).toBeVisible();
    
    // Verify file appears in list with processing status
    await expect(page.getByText('large-document.pdf')).toBeVisible();
    await expect(page.getByText('Processing...')).toBeVisible();
  });

  test('should handle concurrent file uploads', async ({ page }) => {
    // Mock concurrent upload responses
    await testHelpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-concurrent-123',
      job_id: 'job-concurrent-456',
      message: 'File uploaded successfully',
      status: 'processing'
    }, 201);

    await page.goto('/dashboard/documents');
    
    // Create multiple files
    const files = [
      new File(['Content 1'], 'file1.pdf', { type: 'application/pdf' }),
      new File(['Content 2'], 'file2.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }),
      new File(['Content 3'], 'file3.txt', { type: 'text/plain' })
    ];
    
    // Upload multiple files simultaneously
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles(files);
    
    // Wait for all uploads to complete
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify all files appear in list
    await expect(page.getByText('file1.pdf')).toBeVisible();
    await expect(page.getByText('file2.docx')).toBeVisible();
    await expect(page.getByText('file3.txt')).toBeVisible();
    
    // Verify concurrent upload indicator
    await expect(page.getByText(/uploading multiple files/i)).toBeVisible();
  });

  test('should handle corrupted file uploads', async ({ page }) => {
    // Mock corrupted file error response
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'File appears to be corrupted or invalid',
      message: 'Unable to process file: invalid format'
    }, 400);

    await page.goto('/dashboard/documents');
    
    // Create a corrupted file
    const corruptedFile = new File(['Corrupted content'], 'corrupted.pdf', {
      type: 'application/pdf'
    });
    
    // Upload corrupted file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([corruptedFile]);
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify error message is displayed
    await testHelpers.expectToast('File appears to be corrupted or invalid', 'error');
    
    // Verify file is not added to list
    await expect(page.getByText('corrupted.pdf')).not.toBeVisible();
  });

  test('should handle unsupported file types', async ({ page }) => {
    // Mock unsupported file type error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'File type not supported',
      message: 'Only PDF, DOC, DOCX, TXT, and MD files are allowed'
    }, 400);

    await page.goto('/dashboard/documents');
    
    // Create unsupported file
    const unsupportedFile = new File(['Content'], 'file.exe', {
      type: 'application/x-msdownload'
    });
    
    // Upload unsupported file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([unsupportedFile]);
    
    // Wait for error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify error message is displayed
    await testHelpers.expectToast('File type not supported', 'error');
    
    // Verify file is not added to list
    await expect(page.getByText('file.exe')).not.toBeVisible();
  });

  test('should handle file upload with network interruption', async ({ page }) => {
    let uploadStarted = false;
    let uploadInterrupted = false;

    // Mock upload with network interruption
    await page.route('**/api/v1/documents/upload', async (route) => {
      if (!uploadStarted) {
        uploadStarted = true;
        // Simulate network interruption after 2 seconds
        setTimeout(() => {
          uploadInterrupted = true;
          (window as any).__uploadInterrupted = true;
        }, 2000);
        // Don't fulfill the request to simulate network failure
      }
    });

    await page.goto('/dashboard/documents');
    
    // Create a file
    const file = new File(['Content'], 'test.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for upload to start
    await page.waitForFunction(() => uploadStarted, { timeout: 5000 });
    
    // Wait for network interruption
    await page.waitForFunction(() => uploadInterrupted, { timeout: 10000 });
    
    // Verify network error message is displayed
    await expect(page.getByText(/network error/i)).toBeVisible();
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry upload/i })).toBeVisible();
  });

  test('should handle file upload with server timeout', async ({ page }) => {
    // Mock server timeout
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'Upload timeout',
      message: 'File upload took too long to complete'
    }, 408);

    await page.goto('/dashboard/documents');
    
    // Create a file
    const file = new File(['Content'], 'timeout.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for timeout response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify timeout error message is displayed
    await testHelpers.expectToast('Upload timeout', 'error');
    
    // Verify retry button is available
    await expect(page.getByRole('button', { name: /retry upload/i })).toBeVisible();
  });

  test('should handle file upload with insufficient storage', async ({ page }) => {
    // Mock storage quota exceeded error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'Storage quota exceeded',
      message: 'You have reached your storage limit. Please upgrade your plan or delete some files.'
    }, 413);

    await page.goto('/dashboard/documents');
    
    // Create a file
    const file = new File(['Content'], 'quota.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for quota error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify quota error message is displayed
    await testHelpers.expectToast('Storage quota exceeded', 'error');
    
    // Verify upgrade button is available
    await expect(page.getByRole('button', { name: /upgrade plan/i })).toBeVisible();
  });

  test('should handle file upload with duplicate filename', async ({ page }) => {
    // Mock duplicate filename error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'File with this name already exists',
      message: 'A file with the name "duplicate.pdf" already exists. Please rename the file or choose to replace it.'
    }, 409);

    await page.goto('/dashboard/documents');
    
    // Create a file with duplicate name
    const file = new File(['Content'], 'duplicate.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for duplicate error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify duplicate error message is displayed
    await testHelpers.expectToast('File with this name already exists', 'error');
    
    // Verify replace/rename options are available
    await expect(page.getByRole('button', { name: /replace file/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /rename file/i })).toBeVisible();
  });

  test('should handle file upload with malicious content', async ({ page }) => {
    // Mock malicious content error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'File contains potentially malicious content',
      message: 'The file has been rejected due to security concerns'
    }, 400);

    await page.goto('/dashboard/documents');
    
    // Create a file with suspicious content
    const maliciousFile = new File(['<script>alert("xss")</script>'], 'malicious.pdf', {
      type: 'application/pdf'
    });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([maliciousFile]);
    
    // Wait for security error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify security error message is displayed
    await testHelpers.expectToast('File contains potentially malicious content', 'error');
    
    // Verify file is not added to list
    await expect(page.getByText('malicious.pdf')).not.toBeVisible();
  });

  test('should handle file upload with very long filename', async ({ page }) => {
    // Mock filename too long error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'Filename too long',
      message: 'Filename must be less than 255 characters'
    }, 400);

    await page.goto('/dashboard/documents');
    
    // Create a file with very long filename
    const longFilename = 'a'.repeat(300) + '.pdf';
    const file = new File(['Content'], longFilename, { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for filename error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify filename error message is displayed
    await testHelpers.expectToast('Filename too long', 'error');
    
    // Verify file is not added to list
    await expect(page.getByText(longFilename)).not.toBeVisible();
  });

  test('should handle file upload with special characters in filename', async ({ page }) => {
    // Mock special characters error
    await testHelpers.mockApiError('/api/v1/documents/upload', {
      detail: 'Invalid characters in filename',
      message: 'Filename contains invalid characters. Please use only letters, numbers, spaces, hyphens, and underscores.'
    }, 400);

    await page.goto('/dashboard/documents');
    
    // Create a file with special characters
    const file = new File(['Content'], 'file<>:"|?*.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for special characters error response
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify special characters error message is displayed
    await testHelpers.expectToast('Invalid characters in filename', 'error');
    
    // Verify file is not added to list
    await expect(page.getByText('file<>:"|?*.pdf')).not.toBeVisible();
  });

  test('should handle file upload progress tracking', async ({ page }) => {
    let progressUpdates = [];
    let currentProgress = 0;

    // Mock progress updates
    await page.route('**/api/v1/documents/upload/progress', async (route) => {
      currentProgress += 25;
      progressUpdates.push(currentProgress);
      (window as any).__progressUpdates = progressUpdates;
      
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          job_id: 'job-progress-123',
          progress: currentProgress,
          status: currentProgress < 100 ? 'processing' : 'completed',
          message: `Processing... ${currentProgress}%`
        })
      });
    });

    // Mock successful upload
    await testHelpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-progress-123',
      job_id: 'job-progress-123',
      message: 'File uploaded successfully',
      status: 'processing'
    }, 201);

    await page.goto('/dashboard/documents');
    
    // Create a file
    const file = new File(['Content'], 'progress.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for upload to start
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Wait for progress updates
    await page.waitForFunction(() => {
      return (window as any).__progressUpdates?.length >= 4;
    }, { timeout: 10000 });
    
    // Verify progress updates were received
    const updates = await page.evaluate(() => (window as any).__progressUpdates);
    expect(updates).toContain(25);
    expect(updates).toContain(50);
    expect(updates).toContain(75);
    expect(updates).toContain(100);
    
    // Verify progress bar shows completion
    await expect(page.getByRole('progressbar')).toBeVisible();
  });

  test('should handle file upload cancellation', async ({ page }) => {
    let uploadCancelled = false;

    // Mock upload cancellation
    await page.route('**/api/v1/documents/upload', async (route) => {
      // Simulate upload cancellation after 1 second
      setTimeout(() => {
        uploadCancelled = true;
        (window as any).__uploadCancelled = true;
      }, 1000);
      
      // Don't fulfill the request to simulate cancellation
    });

    await page.goto('/dashboard/documents');
    
    // Create a file
    const file = new File(['Content'], 'cancelled.pdf', { type: 'application/pdf' });
    
    // Upload file
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([file]);
    
    // Wait for upload to start
    await page.waitForFunction(() => {
      return document.querySelector('[data-testid="upload-progress"]') !== null;
    }, { timeout: 5000 });
    
    // Click cancel button
    await page.getByRole('button', { name: /cancel upload/i }).click();
    
    // Wait for cancellation
    await page.waitForFunction(() => uploadCancelled, { timeout: 5000 });
    
    // Verify cancellation message is displayed
    await expect(page.getByText(/upload cancelled/i)).toBeVisible();
    
    // Verify file is not added to list
    await expect(page.getByText('cancelled.pdf')).not.toBeVisible();
  });

  test('should handle file upload with multiple file types', async ({ page }) => {
    // Mock successful upload for multiple file types
    await testHelpers.mockApiResponse('/api/v1/documents/upload', {
      document_id: 'doc-multi-123',
      job_id: 'job-multi-456',
      message: 'Files uploaded successfully',
      status: 'processing'
    }, 201);

    await page.goto('/dashboard/documents');
    
    // Create files of different types
    const files = [
      new File(['PDF content'], 'document.pdf', { type: 'application/pdf' }),
      new File(['DOC content'], 'document.doc', { type: 'application/msword' }),
      new File(['DOCX content'], 'document.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }),
      new File(['TXT content'], 'document.txt', { type: 'text/plain' }),
      new File(['MD content'], 'document.md', { type: 'text/markdown' })
    ];
    
    // Upload multiple file types
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles(files);
    
    // Wait for upload to complete
    await testHelpers.waitForApiCall('/api/v1/documents/upload');
    
    // Verify all files appear in list
    await expect(page.getByText('document.pdf')).toBeVisible();
    await expect(page.getByText('document.doc')).toBeVisible();
    await expect(page.getByText('document.docx')).toBeVisible();
    await expect(page.getByText('document.txt')).toBeVisible();
    await expect(page.getByText('document.md')).toBeVisible();
    
    // Verify file type indicators are shown
    await expect(page.getByText('PDF')).toBeVisible();
    await expect(page.getByText('DOC')).toBeVisible();
    await expect(page.getByText('DOCX')).toBeVisible();
    await expect(page.getByText('TXT')).toBeVisible();
    await expect(page.getByText('MD')).toBeVisible();
  });
});
