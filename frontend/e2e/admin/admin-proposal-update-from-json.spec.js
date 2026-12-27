/**
 * E2E tests for updating an existing proposal from a pasted JSON payload.
 *
 * Covers: edit page → paste JSON into import textarea → confirm warning modal →
 * PUT /proposals/:id/update-from-json/ → success toast shown.
 *
 * Different from admin-proposal-create-from-json: targets an existing proposal id.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { selectProposalDestination } from '../helpers/proposal-navigation.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_PROPOSAL_UPDATE_FROM_JSON } from '../helpers/flow-tags.js';

test.describe.configure({ timeout: 60_000 });

const PROPOSAL_ID = 3;
const futureDate = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString();

const mockDraftProposal = {
  id: PROPOSAL_ID,
  uuid: '44444444-4444-4444-4444-444444444444',
  title: 'Update From JSON Test',
  client_name: 'Original Client',
  client_email: 'original@test.com',
  status: 'draft',
  sent_at: null,
  expires_at: futureDate,
  language: 'es',
  total_investment: '3000000',
  currency: 'COP',
  view_count: 0,
  is_active: true,
  sections: [],
  requirement_groups: [],
};

const importJson = JSON.stringify({
  general: { clientName: 'Updated Client' },
  _meta: { title: 'Updated Proposal Title' },
});

const amountImports = [
  {
    name: 'flat decimal with trailing zeros',
    fields: {
      _meta: { total_investment: '2480000.00', optional_metadata: { total_investment: 9000 } },
      investment: { totalInvestment: '5.000', currency: 'COP' },
    },
    amount: '2480000.00',
  },
  { name: 'flat decimal with cents', fields: { _meta: { total_investment: '2480000.37' } }, amount: '2480000.37' },
  { name: 'JSON number', fields: { _meta: { total_investment: 2480000.37 } }, amount: '2480000.37' },
  {
    name: 'nested template metadata',
    fields: { _meta: { optional_metadata: { total_investment: '2480000.37' } } },
    amount: '2480000.37',
  },
  {
    name: 'grouped legacy COP after the template marker',
    fields: { _meta: { optional_metadata: { total_investment: 0 } }, investment: { totalInvestment: 'COP 2.480.000' } },
    amount: '2480000.00',
  },
  {
    name: 'grouped legacy COP with cents',
    fields: { investment: { totalInvestment: '2.480.000,37 COP' } },
    amount: '2480000.37',
  },
  {
    name: 'grouped legacy USD with cents',
    fields: { investment: { totalInvestment: 'USD 2,480,000.37', currency: 'USD' } },
    amount: '2480000.37',
  },
  {
    name: 'template marker without a section amount',
    fields: { _meta: { optional_metadata: { total_investment: 0 } } },
    amount: '3000000.00',
  },
  {
    name: 'blank amount fields',
    fields: { _meta: { total_investment: '  ' }, investment: { totalInvestment: '' } },
    amount: '3000000.00',
  },
  { name: 'missing amount fields', fields: {}, amount: '3000000.00' },
  {
    name: 'explicit zero',
    fields: { _meta: { total_investment: '0.00' }, investment: { totalInvestment: 'COP 2.480.000' } },
    amount: '0.00',
  },
  { name: 'maximum amount precision', fields: { _meta: { total_investment: '9999999999.99' } }, amount: '9999999999.99' },
];

const invalidAmountImports = [
  {
    name: 'invalid primary amount with a valid secondary source',
    fields: { _meta: { total_investment: 'texto 99' }, investment: { totalInvestment: 'COP 2.480.000' } },
  },
  { name: 'excess decimal places', fields: { _meta: { total_investment: '2480000.371' } } },
  { name: 'excess integer digits', fields: { _meta: { total_investment: '10000000000.00' } } },
  { name: 'invalid thousands grouping', fields: { investment: { totalInvestment: 'COP 2.48.000' } } },
];

async function openAmountImport(page, fields, writes, answer = {}, refusal = null) {
  await mockApi(page, async ({ route, apiPath, method }) => {
    if (apiPath === 'auth/check/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
    }
    if (apiPath === 'proposals/3/detail/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockDraftProposal) };
    }
    if (apiPath === 'proposals/3/update-from-json/' && method === 'PUT') {
      const body = route.request().postDataJSON();
      writes.push(body);
      if (refusal) return { status: 400, contentType: 'application/json', body: JSON.stringify(refusal) };
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...mockDraftProposal, total_investment: body.total_investment, ...answer }),
      };
    }
    return null;
  });
  await page.goto('/es-co/panel/proposals/3/edit', { waitUntil: 'domcontentloaded' });
  await selectProposalDestination(page, 'proposal', 'json');
  await page.getByTestId('proposal-import-json-textarea').fill(JSON.stringify({ general: { clientName: 'Cliente ficticio' }, ...fields }));
  await page.getByRole('button', { name: 'Aplicar JSON' }).click();
}

test.describe('Admin Proposal Update From JSON', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: 8300, role: 'admin', is_staff: true },
    });
  });

  // Catches: a document that takes cases out of the discovery without saying which ones.
  test('a document that drops a case names it before saving', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@outcome:error', '@role:admin'],
  }, async ({ page }) => {
    const writes = [];
    const answer = (status, body) => ({ status, contentType: 'application/json', body: JSON.stringify(body) });
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return answer(200, { user: { username: 'admin', is_staff: true } });
      if (apiPath === 'proposals/3/detail/') return answer(200, mockDraftProposal);
      if (apiPath === 'proposals/3/update-from-json/' && method === 'PUT') {
        writes.push(route.request().postDataJSON().sections.requirementsDiscovery);
        return writes.length > 1 ? answer(200, mockDraftProposal) : answer(409, {
          code: 'cases_confirmation_required', detail: 'Se retiran del levantamiento: REQ-002, «Prestar un ejemplar». No se puede deshacer. Revísalo y confirma.', preview_hash: 'h1',
          preview: { withdrawn: [{ req_id: 'REQ-002', title: 'Prestar un ejemplar', test_data: 0 }], test_data_removed: [] },
        });
      }
      return null;
    });
    await page.goto('/es-co/panel/proposals/3/edit', { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'proposal', 'json');
    await page.getByTestId('proposal-import-json-textarea').fill(JSON.stringify({
      general: { clientName: 'Cliente ficticio' }, requirementsDiscovery: { schema_version: 1, markdown: '### REQ-001 — Buscar', revision: 'r1' },
    }));
    await page.getByRole('button', { name: 'Aplicar JSON' }).click();
    await page.getByTestId('confirm-modal-confirm').click();

    await expect(page.getByRole('dialog')).toContainText('Se retiran del levantamiento: REQ-002, «Prestar un ejemplar».');
    expect(writes).toHaveLength(1);
    await page.getByTestId('confirm-modal-confirm').click();
    await expect.poll(() => writes[1]).toMatchObject({ revision: 'r1', confirm: true, preview_hash: 'h1' });
  });

  // PA-377 catches imported monetary strings dropping their decimal separator before the PUT.
  for (const scenario of amountImports) {
    test('sends exact investment for ' + scenario.name, {
      tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@outcome:success', '@role:admin'],
    }, async ({ page }) => {
      const writes = [];
      await openAmountImport(page, scenario.fields, writes);
      await Promise.all([
        page.waitForResponse((response) => (
          response.request().method() === 'PUT' && response.url().endsWith('/proposals/3/update-from-json/')
        )),
        page.getByTestId('confirm-modal-confirm').click(),
      ]);
      expect(writes.map(({ total_investment: amount }) => amount)).toEqual([scenario.amount]);
      await expect(page.getByText('Propuesta actualizada desde JSON.')).toBeVisible();
    });
  }

  for (const scenario of invalidAmountImports) {
    test('blocks investment import for ' + scenario.name, {
      tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@outcome:error', '@role:admin'],
    }, async ({ page }) => {
      const writes = [];
      await openAmountImport(page, scenario.fields, writes);

      await expect(page.getByRole('alert').filter({ hasText: 'importe de inversión' })).toBeVisible();
      expect(writes).toHaveLength(0);
    });
  }

  // Would catch the screen saying only "updated" when the JSON named another client.
  test('says that the proposal keeps its client when the JSON only brings another name', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@outcome:success', '@role:admin'],
  }, async ({ page }) => {
    const notice = 'La propuesta sigue a nombre de Ana Vega. Para pasarla a Beto Gil, cámbiale el cliente en la edición.';
    await openAmountImport(page, amountImports[0].fields, [], { warnings: [notice] });

    await page.getByTestId('confirm-modal-confirm').click();

    await expect(page.getByText('Propuesta actualizada desde JSON.')).toBeVisible();
    await expect(page.getByText(notice)).toBeVisible();
  });

  // Would catch the reason arriving wrapped in the server's field names, or the pasted JSON being lost.
  test('shows why a proposal with a project refuses the client of the JSON', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@outcome:error', '@role:admin'],
  }, async ({ page }) => {
    const reason = 'La propuesta ya tiene proyecto y el JSON trae otro cliente u otro correo.';
    await openAmountImport(page, amountImports[0].fields, [], {}, { error: reason, code: 'proposal_has_project' });

    await page.getByTestId('confirm-modal-confirm').click();

    await expect(page.getByText(reason, { exact: true })).toBeVisible();
    await expect(page.getByTestId('proposal-import-json-textarea')).toHaveValue(/Cliente ficticio/);
  });

  test('pasting JSON and confirming calls PUT update-from-json and shows success toast', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@role:admin'],
  }, async ({ page }) => {
    let updateCalled = false;

    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockDraftProposal) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/update-from-json/` && method === 'PUT') {
        updateCalled = true;
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            ...mockDraftProposal,
            title: 'Updated Proposal Title',
            client_name: 'Updated Client',
            warnings: [],
          }),
        };
      }
      return null;
    });

    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);

    await selectProposalDestination(page, 'proposal', 'json');

    const textarea = page.getByTestId('proposal-import-json-textarea');
    await textarea.fill(importJson);
    await textarea.dispatchEvent('input');

    const applyBtn = page.getByRole('button', { name: 'Aplicar JSON' });
    await expect(applyBtn).toBeVisible({ timeout: 5000 });
    await applyBtn.click();

    await expect(page.getByRole('heading', { name: 'Aplicar JSON' })).toBeVisible({ timeout: 5000 });

    const [response] = await Promise.all([
      page.waitForResponse(r => r.url().includes(`proposals/${PROPOSAL_ID}/update-from-json/`)),
      page.getByTestId('confirm-modal-confirm').click(),
    ]);
    await response.finished();

    expect(updateCalled).toEqual(true);
    await expect(page.getByText('Propuesta actualizada desde JSON.')).toContainText('Propuesta actualizada desde JSON.', { timeout: 5000 });
  });

  test('unknown section keys ride the PUT and the flow still succeeds', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@role:admin'],
  }, async ({ page }) => {
    let putBody = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockDraftProposal) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/update-from-json/` && method === 'PUT') {
        putBody = route.request().postDataJSON();
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ ...mockDraftProposal, warnings: ['Claves de sección ignoradas: seccionInventada.'] }),
        };
      }
      return null;
    });

    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);
    await selectProposalDestination(page, 'proposal', 'json');
    const textarea = page.getByTestId('proposal-import-json-textarea');
    await textarea.fill(JSON.stringify({
      general: { clientName: 'Updated Client' },
      seccionInventada: { x: 1 },
    }));
    await textarea.dispatchEvent('input');
    await page.getByRole('button', { name: 'Aplicar JSON' }).click();
    await expect(page.getByRole('heading', { name: 'Aplicar JSON' })).toBeVisible();
    await Promise.all([
      page.waitForResponse(r => r.url().includes('update-from-json')),
      page.getByTestId('confirm-modal-confirm').click(),
    ]);

    // The backend answers 200 + warnings (pytest-covered); the tab keeps the
    // success toast — the warnings array is not currently surfaced in this UI.
    await expect(page.getByText('Propuesta actualizada desde JSON.')).toContainText('Propuesta actualizada desde JSON.', { timeout: 5000 });
    // handleApplyImportJson() spreads the whole parsed payload (minus _meta/_seller_prompt)
    // into payload.sections, so an unrecognized top-level key rides verbatim under sections.
    expect(putBody.sections.seccionInventada).toEqual({ x: 1 });
  });

  test('re-importing over an expired proposal without touching expires_at succeeds', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@role:admin'],
  }, async ({ page }) => {
    const pastDate = new Date(Date.now() - 10 * 86400000).toISOString();
    const expired = { ...mockDraftProposal, status: 'expired', expires_at: pastDate };
    let updateCalled = false;
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(expired) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/update-from-json/` && method === 'PUT') {
        updateCalled = true;
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...expired, client_name: 'Updated Client' }) };
      }
      return null;
    });

    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);
    await selectProposalDestination(page, 'proposal', 'json');
    const textarea = page.getByTestId('proposal-import-json-textarea');
    await textarea.fill(JSON.stringify({ general: { clientName: 'Updated Client' } }));
    await textarea.dispatchEvent('input');
    await page.getByRole('button', { name: 'Aplicar JSON' }).click();
    await expect(page.getByRole('heading', { name: 'Aplicar JSON' })).toBeVisible();
    await Promise.all([
      page.waitForResponse(r => r.url().includes('update-from-json')),
      page.getByTestId('confirm-modal-confirm').click(),
    ]);

    expect(updateCalled).toEqual(true);
    await expect(page.getByText('Propuesta actualizada desde JSON.')).toContainText('Propuesta actualizada desde JSON.', { timeout: 5000 });
  });

  // Falla si el JSON de otro cliente le saca al contrato los datos de quien firma sin decirlo antes.
  test('says what the JSON of another client does to the contract before applying it', {
    tag: [...ADMIN_PROPOSAL_UPDATE_FROM_JSON, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const signed = { ...mockDraftProposal, contract_signer_on_client_change: 'ask_again' };
    const writes = [];
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(signed);
      if (apiPath === `proposals/${PROPOSAL_ID}/update-from-json/` && method === 'PUT') {
        writes.push(route.request().postDataJSON());
        return json({ ...signed, contract_signer_on_client_change: '' });
      }
      return null;
    });
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);
    await selectProposalDestination(page, 'proposal', 'json');
    const dialog = page.getByRole('dialog').filter({ hasText: 'Esto reemplazará la metadata' });
    const importFor = async (address) => {
      const textarea = page.getByTestId('proposal-import-json-textarea');
      await textarea.fill(JSON.stringify({ general: { clientName: 'Cliente' }, _meta: { client_email: address } }));
      await textarea.dispatchEvent('input');
      await page.getByRole('button', { name: 'Aplicar JSON' }).click();
    };

    await importFor('Original@test.com');
    await expect(dialog).toContainText('de la propuesta. ¿Continuar?');
    await dialog.getByRole('button', { name: 'Cancelar' }).click();
    await expect(dialog).toBeHidden();

    await importFor('nuevo@example.com');
    await expect(dialog).toContainText('El correo del JSON es de otro cliente. Se van a pedir de nuevo los datos del contrato');
    await dialog.getByTestId('confirm-modal-confirm').click();

    await expect(page.getByText('Propuesta actualizada desde JSON.')).toBeVisible();
    expect(writes.map((body) => body.client_email)).toEqual(['nuevo@example.com']);
  });
});

