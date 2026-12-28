/**
 * E2E tests for admin proposal quick-log activity modal.
 *
 * @flow: admin-proposal-quick-log
 *
 * Covers: opening quick-log modal from actions menu, activity type select,
 * description input, local validation, successful submission.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_PROPOSAL_QUICK_LOG } from '../helpers/flow-tags.js';

test.setTimeout(60_000);

const mockProposals = [
  { id: 1, title: 'Quick Log Proposal', client_name: 'Log Client', client_email: 'log@test.com', status: 'sent', total_investment: '5000000', currency: 'COP', view_count: 3, heat_score: 5, is_active: true },
];

function setupMock(page, { logStatus = 201 } = {}) {
  return mockApi(page, async ({ apiPath, route }) => {
    if (apiPath === 'auth/check/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
    }
    if (apiPath === 'proposals/' && route.request().method() === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposals) };
    }
    if (apiPath === 'proposals/dashboard/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ total: 1, by_status: {}, conversion_rate: 0, avg_close_days: 0 }) };
    }
    if (apiPath === 'proposals/alerts/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
    }
    if (apiPath === 'proposals/1/log-activity/' && logStatus !== 201) {
      return { status: logStatus, contentType: 'application/json', body: JSON.stringify({ detail: 'error' }) };
    }
    if (apiPath === 'proposals/1/log-activity/') {
      return { status: 201, contentType: 'application/json', body: JSON.stringify({ id: 99, change_type: 'call', description: 'Test call', created_at: new Date().toISOString() }) };
    }
    return null;
  });
}

async function openQuickLogModal(page) {
  await page.goto('/panel/proposals', { waitUntil: 'domcontentloaded' });
  await expect(page.getByText('Log Client')).toBeVisible({ timeout: 20000 });

  await page.getByTestId('proposal-actions-1').click();

  // Actions modal should open showing the proposal title in the header
  await expect(page.locator('h3').filter({ hasText: 'Quick Log Proposal' })).toBeVisible({ timeout: 5000 });

  // Click "Registrar actividad" action button inside the actions modal
  const actionsModal = page.locator('div.fixed.inset-0').filter({ has: page.locator('h3').filter({ hasText: 'Quick Log Proposal' }) });
  const logAction = actionsModal.locator('button, a').filter({ hasText: 'Registrar actividad' });
  await logAction.click();

  // Quick-log modal should now be visible (different modal with form)
  // Scope to the quick-log modal to avoid matching the inline status <select> in the table
  const quickLogModal = page.locator('div.fixed.inset-0').filter({ has: page.getByRole('heading', { name: 'Registrar actividad' }) });
  await expect(quickLogModal.locator('select')).toBeVisible({ timeout: 5000 });
}

test.describe('Quick Log Activity from Proposals List', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8000, role: 'admin', is_staff: true } });
  });

  test('quick-log modal shows proposal context', {
    tag: [...ADMIN_PROPOSAL_QUICK_LOG, '@role:admin'],
  }, async ({ page }) => {
    await setupMock(page);
    await openQuickLogModal(page);

    // Scope to the quick-log modal — the proposals list table also contains the same client name
    const quickLogModal = page.locator('div.fixed.inset-0').filter({ has: page.getByRole('heading', { name: 'Registrar actividad' }) });
    await expect(quickLogModal.getByText(/Log Client.*Quick Log Proposal/)).toBeVisible();
  });

  test('quick-log modal has activity type selector with 4 options', {
    tag: [...ADMIN_PROPOSAL_QUICK_LOG, '@role:admin'],
  }, async ({ page }) => {
    await setupMock(page);
    await openQuickLogModal(page);

    // Scope to the quick-log modal to avoid the inline status <select>
    const modal = page.locator('div.fixed.inset-0').filter({ has: page.getByRole('heading', { name: 'Registrar actividad' }) });
    const select = modal.locator('select');
    await expect(select).toBeVisible();

    // Verify 4 options
    const options = select.locator('option');
    await expect(options).toHaveCount(4);
  });

  test('submit action remains available before validation', {
    tag: [...ADMIN_PROPOSAL_QUICK_LOG, '@role:admin'],
  }, async ({ page }) => {
    await setupMock(page);
    await openQuickLogModal(page);

    await expect(page.getByTestId('proposal-quick-log-submit')).toBeEnabled();
  });

  test('empty description is reported beside its field', {
    tag: [...ADMIN_PROPOSAL_QUICK_LOG, '@role:admin'],
  }, async ({ page }) => {
    await setupMock(page);
    await openQuickLogModal(page);

    const modal = page.locator('div.fixed.inset-0').filter({ has: page.getByRole('heading', { name: 'Registrar actividad' }) });
    const input = page.getByTestId('proposal-quick-log-description');
    await page.getByTestId('proposal-quick-log-submit').click();

    await expect(input).toHaveAttribute('aria-invalid', 'true');
    const errorId = await input.getAttribute('aria-describedby');
    await expect(modal.locator(`#${errorId}`)).toHaveText('Escribe la descripción de la actividad.');
  });

  test('a quick-log that is not stored keeps its window open with the description', {
    tag: ['@outcome:failure', ...ADMIN_PROPOSAL_QUICK_LOG, '@role:admin'],
  }, async ({ page }) => {
    // Bug caught: the window closed as if the call had been recorded, and its description was gone.
    await setupMock(page, { logStatus: 500 });
    await openQuickLogModal(page);
    const input = page.getByTestId('proposal-quick-log-description');
    await input.fill('Seguimiento telefónico');

    await page.getByTestId('proposal-quick-log-submit').click();

    await expect(page.getByText('No se pudo registrar la actividad. Inténtalo de nuevo.')).toBeVisible();
    await expect(input).toHaveValue('Seguimiento telefónico');
  });

  test('submitting quick-log sends API request and closes modal', {
    tag: [...ADMIN_PROPOSAL_QUICK_LOG, '@role:admin'],
  }, async ({ page }) => {
    await setupMock(page);
    await openQuickLogModal(page);

    const input = page.locator('input[placeholder*="Llamada de seguimiento"]');
    await input.fill('Seguimiento telefónico exitoso');

    const modal = page.locator('div.fixed.inset-0').filter({ has: page.getByRole('heading', { name: 'Registrar actividad' }) });
    const submitBtn = modal.getByRole('button', { name: 'Registrar', exact: true });

    // Wait for API response before asserting modal closure
    await Promise.all([
      page.waitForResponse(r => r.url().includes('log-activity')),
      submitBtn.click(),
    ]);

    // Modal should close after successful submission
    await expect(modal).not.toBeVisible({ timeout: 5000 });
  });
});
