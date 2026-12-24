/**
 * E2E tests for admin proposal contract generation flow.
 *
 * @flow:admin-proposal-contract-generate
 * Covers: ContractParamsModal renders in default and custom modes,
 *         company settings auto-populate, form submission calls API,
 *         contract appears in Documents tab after generation.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { fillRichTextSource, richTextEditorByPlaceholder } from '../helpers/editorial.js';
import { ADMIN_PROPOSAL_CONTRACT_GENERATE } from '../helpers/flow-tags.js';

const PROPOSAL_ID = 1;
const authCheck = { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };

const mockProposal = {
  id: PROPOSAL_ID,
  uuid: '11111111-1111-1111-1111-111111111111',
  title: 'Contract Test Proposal',
  client_name: 'Acme Corp',
  client_email: 'acme@example.com',
  language: 'es',
  status: 'negotiating',
  total_investment: '10000000',
  currency: 'COP',
  view_count: 3,
  sent_at: '2026-03-28T10:00:00Z',
  sections: [
    { id: 1, section_type: 'greeting', title: 'Saludo', order: 0, is_enabled: true, content_json: { clientName: 'Acme Corp' } },
  ],
  requirement_groups: [],
  proposal_documents: [],
  contract_params: null,
};

const companySettings = {
  contractor_full_name: 'Carlos Dev',
  contractor_nit: '1234567890',
  contractor_email: 'carlos@projectapp.co',
  bank_name: 'Bancolombia',
  bank_account_type: 'Ahorros',
  bank_account_number: '123456789',
  contract_city: 'Medellín',
};

const defaultContractTemplate = {
  id: 1,
  name: 'Default Contract Template',
  markdown_content: '# Contract Template\n\nDefault template content.',
};

function buildApiHandler(overrides = {}) {
  const proposal = overrides.proposal || mockProposal;
  return async ({ apiPath, method }) => {
    if (apiPath === 'auth/check/') return authCheck;
    if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(proposal) };
    }
    if (apiPath === 'proposals/company-settings/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(companySettings) };
    }
    if (apiPath === 'proposals/contract-template/default/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(defaultContractTemplate) };
    }
    if (apiPath === `proposals/${PROPOSAL_ID}/contract/save-and-negotiate/` && method === 'POST') {
      return { status: 201, contentType: 'application/json', body: JSON.stringify({ id: 10, document_type: 'contract', title: 'Contrato' }) };
    }
    if (apiPath === `proposals/${PROPOSAL_ID}/documents/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
    }
    return null;
  };
}

const WRITTEN_CONTRACT = {
  contract_source: 'custom',
  custom_contract_markdown: '# Acuerdo con Acme',
  contract_date: '2026-09-28',
};

// As the server sends it: only the detail carries the contract, the list never does.
function sentProposalRow() {
  const row = { ...mockProposal, status: 'sent', available_transitions: ['negotiating', 'rejected'] };
  delete row.contract_params;
  return row;
}

async function negotiateFromTheList(page, row = page) {
  await row.getByLabel('Cambiar estado de la propuesta').click();
  await page.getByRole('option', { name: 'En negociación', exact: true }).click();
}

test.describe('Admin Proposal Contract Generate', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8700, role: 'admin', is_staff: true } });
  });

  test('a failed negotiation from the list preserves the contract draft', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    // Falla si el otro punto de entrada cierra el modal al fallar la generación.
    let proposal = { ...mockProposal, status: 'sent', available_transitions: ['negotiating', 'rejected'] };
    let requests = 0;
    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === 'proposals/alerts/') return { status: 200, contentType: 'application/json', body: '[]' };
      if (apiPath === 'proposals/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([proposal]) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/contract/save-and-negotiate/` && method === 'POST') {
        requests += 1;
        if (requests === 1) return { status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'No se pudo generar el contrato.' }) };
        proposal = { ...proposal, status: 'negotiating', contract_params: route.request().postDataJSON().contract_params };
        return { status: 200, contentType: 'application/json', body: JSON.stringify(proposal) };
      }
      return buildApiHandler({ proposal })({ apiPath, method });
    });
    await page.goto('/es-co/panel/proposals', { waitUntil: 'domcontentloaded' });
    const status = page.getByLabel('Cambiar estado de la propuesta');
    await status.click();
    await page.getByRole('option', { name: 'En negociación', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('tab', { name: 'Contrato personalizado' }).click();
    const customContract = richTextEditorByPlaceholder(dialog, /Pega o escribe tu contrato/);
    await fillRichTextSource(customContract, '# Acuerdo negociado');
    await dialog.getByRole('group', { name: 'Datos del contrato' }).locator('input[type="date"]').fill('2026-09-28');
    await dialog.getByRole('button', { name: 'Generar contrato y negociar', exact: true }).click();

    await expect(dialog.getByRole('alert')).toHaveText('No se pudo generar el contrato.');
    await expect(customContract.getByTestId('rich-text-source-input')).toHaveValue('# Acuerdo negociado');
    await dialog.getByRole('button', { name: 'Generar contrato y negociar', exact: true }).click();
    await expect(dialog).toHaveCount(0);
    await expect(status).toHaveText('En negociación');
  });

  test('negotiating from the list starts from the contract that was already written', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // Falla si, desde la lista, la ventana se abre vacía y al guardar pisa el contrato que ya estaba escrito.
    let row = sentProposalRow();
    let negotiated = null;
    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'proposals/alerts/') return { status: 200, contentType: 'application/json', body: '[]' };
      if (apiPath === 'proposals/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([row]) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/contract/save-and-negotiate/` && method === 'POST') {
        negotiated = route.request().postDataJSON().contract_params;
        row = { ...row, status: 'negotiating' };
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...row, contract_params: negotiated }) };
      }
      return buildApiHandler({ proposal: { ...row, contract_params: WRITTEN_CONTRACT } })({ apiPath, method });
    });
    await page.goto('/es-co/panel/proposals', { waitUntil: 'domcontentloaded' });
    await negotiateFromTheList(page);
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByRole('tab', { name: 'Contrato personalizado' })).toHaveAttribute('aria-selected', 'true');
    await dialog.getByRole('button', { name: 'Generar contrato y negociar', exact: true }).click();

    await expect(dialog).toHaveCount(0);
    await expect(page.getByLabel('Cambiar estado de la propuesta')).toHaveText('En negociación');
    expect(negotiated).toEqual(WRITTEN_CONTRACT);
  });

  test('the contract window waits for the saved contract when the list cannot read it', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    // Falla si, al no poder leer el contrato guardado, la ventana se abre vacía como si no hubiera ninguno.
    const row = sentProposalRow();
    let reads = 0;
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'proposals/alerts/') return { status: 200, contentType: 'application/json', body: '[]' };
      if (apiPath === 'proposals/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([row]) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        reads += 1;
        if (reads === 1) return { status: 503, contentType: 'application/json', body: '{}' };
      }
      return buildApiHandler({ proposal: { ...row, contract_params: WRITTEN_CONTRACT } })({ apiPath, method });
    });
    await page.goto('/es-co/panel/proposals', { waitUntil: 'domcontentloaded' });
    await negotiateFromTheList(page);
    await expect(page.getByText('No se pudo abrir el contrato')).toBeVisible();
    await expect(page.getByRole('dialog')).toHaveCount(0);

    await negotiateFromTheList(page);
    await expect(page.getByRole('dialog').getByText('Acuerdo con Acme')).toBeVisible();
  });

  test('the contract window takes the client the proposal has now, not the one on the list', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // Falla si la ventana completa los datos con la fila, que puede tener el cliente de hace horas.
    const proposal = { ...sentProposalRow(), contract_params: null };
    const oldRow = { ...sentProposalRow(), client_name: 'Cliente Anterior', client_email: 'anterior@example.com' };
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'proposals/alerts/') return { status: 200, contentType: 'application/json', body: '[]' };
      if (apiPath === 'proposals/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([oldRow]) };
      }
      return buildApiHandler({ proposal })({ apiPath, method });
    });
    await page.goto('/es-co/panel/proposals', { waitUntil: 'domcontentloaded' });
    await negotiateFromTheList(page);

    const client = page.getByRole('dialog').getByRole('group', { name: 'EL CONTRATANTE (cliente)' });
    await expect(client.getByLabel('Nombre completo')).toHaveValue('Acme Corp');
    await expect(client.getByLabel('Email de notificación')).toHaveValue('acme@example.com');
  });

  test('the contract goes to the last proposal chosen when the first one answers late', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // Falla si la respuesta tardía de la primera cambia a quién se le guarda el contrato que está en pantalla.
    const acme = { ...sentProposalRow(), proposal_source_hash: 'acme-v1' };
    const beta = { ...acme, id: 2, uuid: '22222222-2222-2222-2222-222222222222', client_name: 'Beta SAS', proposal_source_hash: 'beta-v1' };
    const betaContract = { ...WRITTEN_CONTRACT, custom_contract_markdown: '# Acuerdo con Beta' };
    const reply = (data) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(data) });
    const saved = [];
    let answerAcme;
    const acmeHeld = new Promise((resolve) => { answerAcme = resolve; });
    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'proposals/alerts/') return reply([]);
      if (apiPath === 'proposals/' && method === 'GET') return reply([acme, beta]);
      if (apiPath === 'proposals/1/detail/') {
        await acmeHeld;
        return reply({ ...acme, contract_params: WRITTEN_CONTRACT });
      }
      if (apiPath === 'proposals/2/detail/') return reply({ ...beta, contract_params: betaContract });
      if (apiPath.endsWith('/contract/save-and-negotiate/')) {
        saved.push({ to: apiPath, ...route.request().postDataJSON() });
        return reply({ ...beta, status: 'negotiating' });
      }
      return buildApiHandler()({ apiPath, method });
    });
    await page.goto('/es-co/panel/proposals', { waitUntil: 'domcontentloaded' });
    await negotiateFromTheList(page, page.getByRole('row').filter({ hasText: 'Acme Corp' }));
    await negotiateFromTheList(page, page.getByRole('row').filter({ hasText: 'Beta SAS' }));
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByText('Acuerdo con Beta')).toBeVisible();

    const late = page.waitForResponse((response) => response.url().includes('/proposals/1/detail/'));
    answerAcme();
    await late;
    await dialog.getByRole('button', { name: 'Generar contrato y negociar', exact: true }).click();

    await expect(dialog).toHaveCount(0);
    expect(saved).toEqual([{ to: 'proposals/2/contract/save-and-negotiate/', contract_params: betaContract, source_hash: 'beta-v1' }]);
  });

  test('Documents tab visible for negotiating proposal with contract section', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler());
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`);
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByRole('tab', { name: 'Documentos' })).toBeVisible();
  });

  test('Documents tab is visible for sent proposals; contract generator only renders once negotiating', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler({
      proposal: { ...mockProposal, status: 'sent' },
    }));
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByRole('tab', { name: 'Documentos' })).toBeVisible();
    await expect(page.getByRole('button', { name: /Generar contrato/i })).toHaveCount(0);
  });

  test('Documents tab is visible for viewed proposals; contract generator only renders once negotiating', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler({
      proposal: { ...mockProposal, status: 'viewed' },
    }));
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByRole('tab', { name: 'Documentos' })).toBeVisible();
    await expect(page.getByRole('button', { name: /Generar contrato/i })).toHaveCount(0);
  });

  test('contract section shows "No generado" when no contract exists', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler());
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByText(/No generado/)).toBeVisible();
  });

  test('contract actions are enabled once proposal is negotiating', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler());
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByRole('button', { name: /Generar contrato/i })).toBeEnabled();
    await expect(page.getByText('Disponible en negociación')).toHaveCount(0);
  });

  test('opens ContractParamsModal in default mode with company settings', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler());
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await page.getByRole('button', { name: /Generar contrato/i }).click();

    // Modal header
    await expect(page.getByText('Generar contrato de desarrollo')).toBeVisible();
    // Default mode tab selected
    await expect(page.getByRole('tab', { name: /Contrato por defecto/i })).toBeVisible();
    // Contractor section
    await expect(page.getByText('EL CONTRATISTA')).toBeVisible();
    // Client section
    await expect(page.getByText('EL CONTRATANTE')).toBeVisible();
  });

  test('can toggle to custom Markdown mode', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildApiHandler());
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await page.getByRole('button', { name: /Generar contrato/i }).click();

    // Toggle to custom mode
    await page.getByRole('tab', { name: /Contrato personalizado/i }).click();
    await expect(
      richTextEditorByPlaceholder(page.getByRole('dialog'), /Pega o escribe tu contrato/i)
        .getByTestId('rich-text-visual-input'),
    ).toBeVisible();
    // Preview toggle (scope to modal — "Vista previa" also exists as PDF preview labels in documents list).
    await expect(page.getByRole('dialog').getByRole('button', { name: /Vista previa/i })).toBeVisible();
  });

  test('generating the first contract during negotiation calls the contract update API', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    // A client-started negotiation has no contract yet; generating it must not
    // retry the negotiating transition, which the backend refuses.
    let updatePayload = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposal) };
      }
      if (apiPath === 'proposals/company-settings/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(companySettings) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/contract/update/` && method === 'PATCH') {
        updatePayload = route.request().postDataJSON();
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposal) };
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit?tab=documents`);
    await page.waitForLoadState('domcontentloaded');

    await page.getByRole('button', { name: /Generar contrato/i }).click();
    await page.getByRole('tab', { name: /Contrato personalizado/i }).click();
    await fillRichTextSource(
      richTextEditorByPlaceholder(page.getByRole('dialog'), /Pega o escribe tu contrato/i),
      '# Mi contrato\n\nContenido del contrato.',
    );
    await page
      .getByRole('group', { name: 'Datos del contrato' })
      .locator('input[type="date"]')
      .fill('2026-04-15');

    await page.getByRole('dialog').getByRole('button', { name: 'Generar contrato', exact: true }).click();
    await expect(() => expect(updatePayload).not.toBeNull()).toPass({ timeout: 5000 });
    expect(updatePayload.variant).toBe('combined');
    expect(updatePayload.contract_params).toEqual({
      contract_source: 'custom',
      custom_contract_markdown: '# Mi contrato\n\nContenido del contrato.',
      contract_date: '2026-04-15',
    });
  });

  test('moving a sent proposal to negotiation calls save-and-negotiate API', {
    tag: [...ADMIN_PROPOSAL_CONTRACT_GENERATE, '@role:admin'],
  }, async ({ page }) => {
    // The endpoint answers with the proposal detail, which the store adopts.
    let negotiatePayload = null;
    const sentProposal = { ...mockProposal, status: 'sent', available_transitions: ['negotiating', 'rejected'] };
    const negotiatingProposal = {
      ...sentProposal,
      status: 'negotiating',
      available_transitions: ['accepted', 'rejected'],
      contract_params: {
        contract_source: 'custom',
        custom_contract_markdown: '# Mi contrato\n\nContenido del contrato.',
        contract_date: '2026-04-15',
      },
    };
    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(sentProposal) };
      }
      if (apiPath === 'proposals/company-settings/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(companySettings) };
      }
      if (apiPath === 'proposals/contract-template/default/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(defaultContractTemplate) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/contract/save-and-negotiate/` && method === 'POST') {
        negotiatePayload = route.request().postDataJSON();
        return { status: 200, contentType: 'application/json', body: JSON.stringify(negotiatingProposal) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/documents/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
      }
      return null;
    });

    // The next-action button lives on the General tab, the default one.
    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`);
    await page.waitForLoadState('domcontentloaded');
    await expect(page.getByTestId('proposal-next-action-negotiate')).toBeVisible();

    // Toggle to custom mode and type Markdown (simpler than filling all default fields)
    await page.getByTestId('proposal-next-action-negotiate').click();
    await page.getByRole('tab', { name: /Contrato personalizado/i }).click();
    await fillRichTextSource(
      richTextEditorByPlaceholder(page.getByRole('dialog'), /Pega o escribe tu contrato/i),
      '# Mi contrato\n\nContenido del contrato.',
    );

    // Fill contract date
    const dateInput = page
      .getByRole('group', { name: 'Datos del contrato' })
      .locator('input[type="date"]');
    await dateInput.fill('2026-04-15');

    await page.getByRole('button', { name: /Generar contrato y negociar/i }).click();
    await expect(() => expect(negotiatePayload).not.toBeNull()).toPass({ timeout: 5000 });
    expect(negotiatePayload.contract_params).toEqual({
      contract_source: 'custom',
      custom_contract_markdown: '# Mi contrato\n\nContenido del contrato.',
      contract_date: '2026-04-15',
    });

    // The next action follows the new status.
    await expect(page.getByTestId('proposal-next-action-launch')).toHaveText('Completar revisión');
    await expect(page.getByTestId('proposal-next-action-negotiate')).toHaveCount(0);
  });
});
