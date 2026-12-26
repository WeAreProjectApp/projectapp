/**
 * E2E tests for inline status change from the proposals table.
 *
 * Covers: admin changes proposal status via the badge select (admin mode:
 * every status selectable, forced jumps require confirmation), API call to
 * PATCH update-status, and Spanish labels grouped by natural vs forced.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_PROPOSAL_INLINE_STATUS_CHANGE } from '../helpers/flow-tags.js';

const mockProposals = [
  { id: 1, title: 'Proposal A', client_name: 'Client A', status: 'viewed', client_email: 'a@test.com', total_investment: '5000000', currency: 'COP', available_transitions: ['negotiating', 'rejected'] },
  { id: 2, title: 'Proposal B', client_name: 'Client B', status: 'sent', client_email: 'b@test.com', total_investment: '3000000', currency: 'COP' },
  { id: 3, title: 'Proposal C', client_name: 'Client C', status: 'accepted', client_email: 'c@test.com', total_investment: '8000000', currency: 'COP', available_transitions: ['finished'] },
  { id: 4, title: 'Proposal D', client_name: 'Client D', status: 'draft', client_email: 'd@test.com', total_investment: '2000000', currency: 'COP', available_transitions: ['sent'] },
];

function setupMock(page, { onStatusUpdate = null, emailDelivery = null } = {}) {
  return mockApi(page, async ({ apiPath, route }) => {
    if (apiPath === 'auth/check/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
    }
    if (apiPath === 'proposals/1/detail/') {
      const detail = { ...mockProposals[0], sections: [], requirement_groups: [], expires_at: '2099-06-30T00:00:00Z' };
      return { status: 200, contentType: 'application/json', body: JSON.stringify(detail) };
    }
    if (apiPath === 'proposals/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposals) };
    }
    if (apiPath === 'proposals/dashboard/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({}) };
    }
    if (apiPath === 'proposals/alerts/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
    }
    const statusMatch = apiPath.match(/^proposals\/(\d+)\/update-status\/$/);
    if (statusMatch) {
      const body = JSON.parse(route.request().postData() || '{}');
      if (onStatusUpdate) onStatusUpdate(Number(statusMatch[1]), body);
      const source = mockProposals.find((p) => p.id === Number(statusMatch[1])) || mockProposals[0];
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...source, status: body.status, available_transitions: [], ...(emailDelivery ? { email_delivery: emailDelivery } : {}) }),
      };
    }
    return null;
  });
}

async function gotoProposals(page) {
  await page.goto('/panel/proposals');
  await page.waitForResponse((resp) => resp.url().includes('/proposals') && resp.status() === 200);
}

async function chooseStatus(page, control, label) {
  await control.click();
  await page.getByRole('option', { name: label, exact: true }).click();
}

async function openDocuments(page) {
  await setupMock(page);
  await page.goto('/panel/proposals/1/edit?tab=documents', { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('heading', { name: 'Documentos para formalización' })).toBeVisible();
  return page.getByRole('combobox', { name: 'Cambiar estado de la propuesta' });
}

async function expectReadableStatuses(listbox) {
  await expect(listbox).toBeVisible();
  const labels = ['Vista', 'Flujo normal', 'En negociación', 'Rechazada', 'Forzar estado'];
  const wrapped = await Promise.all(labels.map(async label => {
    const lines = await listbox.getByText(label, { exact: true }).evaluate(element => {
      const range = document.createRange();
      range.selectNodeContents(element);
      return range.getClientRects().length;
    });
    return lines === 1 ? null : { label, lines };
  }));
  expect(wrapped.filter(Boolean)).toEqual([]);
}

test.describe('Admin Proposal Inline Status Change', () => {
  test.describe.configure({ timeout: 60_000 });

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8000, role: 'admin', is_staff: true } });
  });

  test('forced finished status PATCHes after confirmation', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const updates = [];
    await setupMock(page, { onStatusUpdate: (id, body) => updates.push({ id, body }) });
    await gotoProposals(page);

    // 'finished' is not a natural transition from 'viewed' → forced confirm.
    // Approval is covered by the explicit review-modal flow, not this generic confirmation.
    const row = page.getByRole('row').filter({ hasText: 'Proposal A' });
    const statusSelect = row.getByRole('combobox');
    await expect(statusSelect).toBeVisible();
    await chooseStatus(page, statusSelect, 'Finalizada');

    const confirmButton = page.getByTestId('confirm-modal-confirm');
    await expect(confirmButton).toBeVisible();
    expect(updates).toHaveLength(0);
    const responsePromise = page.waitForResponse((resp) => resp.url().includes('update-status') && resp.status() === 200);
    await confirmButton.click();
    await responsePromise;

    expect(updates).toEqual([{ id: 1, body: { status: 'finished' } }]);
  });

  test('natural transition PATCHes without confirmation', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const updates = [];
    await setupMock(page, { onStatusUpdate: (id, body) => updates.push({ id, body }) });
    await gotoProposals(page);

    // 'rejected' is a natural transition from 'viewed' → no confirm dialog.
    const row = page.getByRole('row').filter({ hasText: 'Proposal A' });
    const responsePromise = page.waitForResponse((resp) => resp.url().includes('update-status') && resp.status() === 200);
    await chooseStatus(page, row.getByRole('combobox'), 'Rechazada');
    await responsePromise;

    expect(updates).toEqual([{ id: 1, body: { status: 'rejected' } }]);
  });

  test('renders every status with Spanish labels grouped by natural vs forced', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await setupMock(page);
    await gotoProposals(page);

    const row = page.getByRole('row').filter({ hasText: 'Proposal A' });
    const statusSelect = row.getByRole('combobox');
    await expect(statusSelect).toBeVisible();

    await statusSelect.click();
    const listbox = page.getByRole('listbox', { name: 'Cambiar estado de la propuesta' });
    await expectReadableStatuses(listbox);
    const labels = await listbox.getByRole('option').allTextContents();
    expect(labels).toEqual(expect.arrayContaining([
      'Vista', 'En negociación', 'Rechazada', 'Borrador', 'Enviada', 'Aceptada', 'Finalizada', 'Expirada',
    ]));
    await expect(listbox).toContainText('Flujo normal');
    await expect(listbox).toContainText('Forzar estado');
    await expect(listbox.getByRole('option', { name: 'En negociación', exact: true })).toHaveCount(1);
    await expect(listbox.getByRole('option', { name: 'Rechazada', exact: true })).toHaveCount(1);
  });

  test('accepted proposal exposes finished as a natural inline option', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await setupMock(page);
    await gotoProposals(page);

    const row = page.getByRole('row').filter({ hasText: 'Proposal C' });
    const statusSelect = row.getByRole('combobox');
    await expect(statusSelect).toBeVisible();
    await statusSelect.click();
    const listbox = page.getByRole('listbox', { name: 'Cambiar estado de la propuesta' });
    await expect(listbox).toContainText('Flujo normal');
    await expect(listbox.getByRole('option', { name: 'Finalizada', exact: true })).toHaveCount(1);
  });

  test('draft to sent surfaces the email_delivery failure toast', {
    tag: ['@outcome:failure', ...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin'],
  }, async ({ page }) => {
    await setupMock(page, {
      emailDelivery: { ok: false, reason: 'placeholder_email', detail: 'El cliente no tiene un email real configurado.' },
    });
    await gotoProposals(page);

    const row = page.getByRole('row').filter({ hasText: 'Proposal D' });
    await chooseStatus(page, row.getByRole('combobox'), 'Enviada');
    // draft → sent is natural but always confirms ("Enviar propuesta").
    await expect(page.getByText('Enviar propuesta')).toBeVisible();
    await Promise.all([
      page.waitForResponse((resp) => resp.url().includes('update-status')),
      page.getByTestId('confirm-modal-confirm').click(),
    ]);

    await expect(page.getByText('El cliente no tiene un email real configurado.').first()).toBeVisible();
  });

  // Falla si finalizar sin a quién avisar se anuncia como si hubiera salido el correo, u ofrece un «Reenviar» que el servidor siempre rechaza.
  test('finishing a proposal without a client email says that nobody was told', {
    tag: ['@outcome:failure', ...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin'],
  }, async ({ page }) => {
    const detail = 'No salió el aviso al cliente porque la propuesta no tiene correo.';
    await setupMock(page, { emailDelivery: { ok: false, reason: 'placeholder_email', detail } });
    await gotoProposals(page);

    const row = page.getByRole('row').filter({ hasText: 'Proposal C' });
    await chooseStatus(page, row.getByRole('combobox'), 'Finalizada');
    await page.getByTestId('confirm-modal-confirm').click();

    const notice = page.getByRole('alert').filter({ hasText: `Proposal C: ${detail}` });
    await expect(notice).toBeVisible();
    await expect(notice.getByRole('button', { name: 'Reenviar', exact: true })).toHaveCount(0);
  });

  test('actions modal exposes the Cambiar estado row with the same select', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const updates = [];
    await setupMock(page, { onStatusUpdate: (id, body) => updates.push({ id, body }) });
    await gotoProposals(page);

    await page.getByTestId('proposal-actions-1').click();
    const modal = page.getByRole('dialog').filter({ hasText: 'Cambiar estado' });
    await expect(modal).toBeVisible();
    await modal.getByRole('combobox', { name: 'Cambiar estado de la propuesta' }).click();
    const listbox = page.getByRole('listbox', { name: 'Cambiar estado de la propuesta' });
    await expectReadableStatuses(listbox);
    await Promise.all([
      page.waitForResponse((resp) => resp.url().includes('update-status')),
      listbox.getByRole('option', { name: 'Rechazada' }).click(),
    ]);
    expect(updates).toEqual([{ id: 1, body: { status: 'rejected' } }]);
  });

  // Falla si las opciones vuelven a heredar el ancho reducido de la píldora.
  test('documents shows readable status labels beside a compact trigger', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const trigger = await openDocuments(page);
    await expect(trigger).toHaveText('Vista');
    const closed = await trigger.boundingBox();
    await trigger.click();
    const listbox = page.getByRole('listbox', { name: 'Cambiar estado de la propuesta' });
    await expectReadableStatuses(listbox);
    expect((await trigger.boundingBox()).width).toBeCloseTo(closed.width, 0);
    expect((await listbox.boundingBox()).width).toBeGreaterThan(closed.width);
  });

  // Falla si el menú sale de la pantalla o pierde el foco al recorrerlo con teclado.
  test('mobile documents keeps keyboard navigation inside the status menu', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 480 });
    const trigger = await openDocuments(page);
    await trigger.press('ArrowDown');
    const listbox = page.getByRole('listbox', { name: 'Cambiar estado de la propuesta' });
    await expectReadableStatuses(listbox);
    await expect(listbox).toBeInViewport({ ratio: 1 });
    await page.keyboard.press('End');
    const last = listbox.getByRole('option', { name: 'Expirada' });
    await expect(last).toBeInViewport({ ratio: 1 });
    await expect(trigger).toHaveAttribute('aria-activedescendant', await last.getAttribute('id'));
    expect(await listbox.evaluate(menu => menu.scrollTop)).toBeGreaterThan(0);
    await page.keyboard.press('Escape');
    await expect(listbox).toBeHidden();
    await expect(trigger).toBeFocused();
    await expect(trigger).toHaveText('Vista');
  });

  test('edit page header select PATCHes the status inline', {
    tag: [...ADMIN_PROPOSAL_INLINE_STATUS_CHANGE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const updates = [];
    await setupMock(page, { onStatusUpdate: (_id, body) => updates.push(body) });
    await page.goto('/panel/proposals/1/edit', { waitUntil: 'domcontentloaded' });

    const headerSelect = page.getByRole('combobox', { name: 'Cambiar estado de la propuesta' });
    await expect(headerSelect).toBeVisible({ timeout: 15000 });
    await Promise.all([
      page.waitForResponse((resp) => resp.url().includes('update-status')),
      chooseStatus(page, headerSelect, 'Rechazada'),
    ]);
    expect(updates).toEqual([{ status: 'rejected' }]);
  });
});
