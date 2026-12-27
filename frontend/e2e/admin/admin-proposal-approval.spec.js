/**
 * Explicit approval review from the Panel, with the API as the mocked boundary.
 * Catches approval provisioning before confirmation, unconfirmed approvals,
 * custom contracts being replaced by originals, dropped form values on errors,
 * duplicated confirmation on retry, inaccessible Escape, and modal overflow.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { viewportUse } from '../helpers/viewports.js';
import { expectCompactModal } from '../helpers/modal-layout.js';
import { selectProposalDestination } from '../helpers/proposal-navigation.js';

test.setTimeout(60_000);

const SOURCE_HASH = 'a'.repeat(64);
const json = (body, status = 200) => ({ status, contentType: 'application/json', body: JSON.stringify(body) });

function buildFixture({
  status = 'negotiating',
  confirmed = false,
  linkedProject = confirmed,
  optionalDocuments = [],
  selectedDocumentIds = [],
  signerName = '',
} = {}) {
  const client = { id: 101, name: 'Cliente Atlas', email: 'atlas@example.test', phone: '+573001234567', company: 'Atlas', nit: '900123456', billing_code: 'ATLAS' };
  const project = { id: 41, name: 'Portal Atlas', client_profile_id: client.id, client_name: client.name, client: { id: 701, profile_id: client.id } };
  const proposal = {
    id: 71, uuid: '11111111-1111-4111-8111-111111111171', title: 'Propuesta Portal Atlas',
    client_name: client.name, client_email: client.email, client_phone: client.phone, client,
    status, language: 'es', total_investment: '5000000', currency: 'COP',
    is_active: true, view_count: 2, heat_score: 0, sections: [], requirement_groups: [],
    created_at: '2026-09-01T12:00:00Z', expires_at: '2099-01-01T12:00:00Z',
    available_transitions: status === 'accepted' ? ['finished'] : ['accepted', 'rejected'],
    project_review_required: status === 'accepted' && !confirmed,
    linked_project: linkedProject ? project : null,
    platform_onboarding_status: confirmed ? 'completed' : null,
  };
  return {
    client,
    project,
    projects: [project],
    clients: [client],
    proposal,
    confirmed,
    optionalDocuments,
    selectedDocumentIds,
    signerName,
    submissions: [],
    otherMutations: [],
  };
}

function preview(state) {
  return {
    source_hash: SOURCE_HASH,
    client: { ...state.client, profile_id: state.client.id },
    linked_project: state.proposal.linked_project,
    commercial_summary: {
      title: state.proposal.title, total_investment: state.proposal.total_investment, currency: 'COP',
      payment_milestones: [{ label: 'Anticipo', percentage: 50, amount: '2500000' }],
      hosting_tiers: [{ months: 1, total: '150000' }],
    },
    contracts: {
      modality: 'single', available: true, error: null,
      documents: [{ id: 601, title: 'Contrato de producto y servicio Atlas', document_type: 'contract' }],
      signer_name: state.signerName, has_own_text: false,
    },
    optional_documents: state.optionalDocuments,
    selected_document_ids: state.selectedDocumentIds,
    confirmed: state.confirmed,
    confirmed_files: state.confirmed ? [
      { id: 801, title: 'Detalle comercial', document_type: 'commercial', filename: 'comercial.pdf' },
      { id: 802, title: 'Detalle técnico', document_type: 'technical', filename: 'tecnico.pdf' },
    ] : [],
    proposal: { ...state.proposal },
  };
}

function readSubmission(request) {
  const contentType = request.headers()['content-type'] || '';
  if (!contentType.startsWith('multipart/form-data')) {
    return { payload: request.postDataJSON(), files: [] };
  }
  const boundary = contentType.match(/boundary=(?:"([^"]+)"|([^;]+))/);
  const parts = request.postDataBuffer().toString('utf8').split(`--${boundary[1] || boundary[2]}`).slice(1, -1);
  let payload;
  const files = [];
  for (const part of parts) {
    const separator = part.indexOf('\r\n\r\n');
    const header = part.slice(0, separator);
    const value = part.slice(separator + 4, -2);
    const name = header.match(/name="([^"]+)"/)?.[1];
    const filename = header.match(/filename="([^"]+)"/)?.[1];
    if (name === 'payload') payload = JSON.parse(value);
    if (name === 'custom_files[]') files.push({ filename, content: value });
  }
  return { payload, files };
}

async function mockApproval(page, state, { rejectFirst = null } = {}) {
  await mockApi(page, async ({ apiPath, method, route }) => {
    if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true, is_superuser: true } });
    if (apiPath === 'proposals/') return json([{ ...state.proposal }]);
    if (apiPath === 'proposals/dashboard/') return json({});
    if (apiPath === 'proposals/alerts/') return json([]);
    if (apiPath === 'proposals/71/detail/') return json({ ...state.proposal });
    if (apiPath === 'proposals/client-profiles/search/' || apiPath === 'proposals/client-profiles/') {
      if (method === 'GET') return json(state.clients);
    }
    if (apiPath === 'accounting/projects/') return json({ results: state.projects });
    if (apiPath === 'projects/') return json({ results: state.projects, meta: { total: state.projects.length } });
    if (apiPath === 'project-states/') return json([{ id: 2, name: 'En desarrollo', is_active: true, merged_into: null, system_key: 'development' }]);
    if (apiPath === 'project-state-groups/') return json([]);
    if (apiPath === 'proposals/71/approval/' && method === 'GET') return json(preview(state));
    if (apiPath === 'proposals/71/approval/' && method === 'POST') {
      const submission = readSubmission(route.request());
      state.submissions.push(submission);
      if (rejectFirst && state.submissions.length === 1) return json(rejectFirst.body, rejectFirst.status);
      if (submission.payload.action === 'defer') {
        Object.assign(state.proposal, {
          status: 'accepted', project_review_required: true, linked_project: null,
          platform_onboarding_status: 'pending', available_transitions: ['finished'],
        });
        return json({ ...preview(state), action: 'defer', idempotent: false });
      }
      if (submission.payload.action === 'retry') {
        return json({
          ...preview(state), draft_client: { ...state.draftClient, profile_id: state.draftClient.id },
          action: 'retry', idempotent: true,
        });
      }
      const legacyProposal = { ...state.proposal, client: { ...state.client } };
      state.confirmed = true;
      state.selectedDocumentIds = submission.payload.selected_document_ids || [];
      const chosen = submission.payload.new_client
        ? { ...submission.payload.new_client, id: 102 }
        : state.clients.find((client) => client.id === submission.payload.client_profile_id) || state.client;
      // The server makes up an address for a client that has none.
      state.draftClient = chosen.email ? chosen : { ...chosen, email: `cliente_${chosen.id}@temp.example.com`, is_email_placeholder: true };
      if (submission.payload.new_client) state.clients.push(state.draftClient);
      if (submission.payload.new_project) {
        state.project = { id: 42, name: submission.payload.new_project.name, client_profile_id: state.draftClient.id };
        state.projects.push(state.project);
      } else if (submission.payload.project_id) {
        state.project = state.projects.find((project) => project.id === submission.payload.project_id) || state.project;
      }
      // A client without email leaves the proposal with its own address, unless it was the previous client's.
      const ownAddress = state.draftClient.id === state.proposal.client.id ? state.proposal.client_email : '';
      Object.assign(state.proposal, {
        status: 'accepted', project_review_required: false, linked_project: state.project,
        client: { ...state.draftClient }, client_name: state.draftClient.name,
        client_email: state.draftClient.is_email_placeholder ? ownAddress : state.draftClient.email,
        client_phone: state.draftClient.phone,
        platform_onboarding_status: 'completed', available_transitions: ['finished'],
      });
      return json({
        ...preview(state),
        proposal: {
          ...legacyProposal, status: 'accepted', project_review_required: false,
          linked_project: state.project, platform_onboarding_status: 'completed', available_transitions: ['finished'],
          client_email: state.proposal.client_email,
        },
        draft_client: { ...state.draftClient, profile_id: state.draftClient.id },
        linked_project: state.project, action: submission.payload.action, idempotent: false,
      });
    }
    if (method !== 'GET') state.otherMutations.push({ apiPath, method });
    return null;
  });
}

async function openList(page) {
  await page.goto('/panel/proposals', { waitUntil: 'domcontentloaded' });
  await expect(page.getByTestId('proposal-actions-71')).toBeVisible({ timeout: 25_000 });
}

async function chooseProposalStatus(page, control, label) {
  await control.click();
  await page.getByRole('option', { name: label, exact: true }).click();
}

test.beforeEach(async ({ page }) => {
  await setAuthLocalStorage(page, { token: 'approval-e2e-token', userAuth: { id: 8000, role: 'admin', is_staff: true, is_superuser: true } });
});

async function openInlineApproval(page) {
  const row = page.getByRole('row').filter({ has: page.getByTestId('proposal-open-71') });
  await chooseProposalStatus(page, row.getByRole('combobox'), 'Aceptada');
  await expect(page.getByTestId('approval-confirm')).toBeEnabled();
}

async function selectExistingProject(page) {
  const modal = page.getByTestId('proposal-approval-modal');
  await modal.getByRole('radio', { name: 'Select existing project', exact: true }).check();
  await modal.getByTestId('approval-project').selectOption('41');
}

function customFiles() {
  return [
    { name: 'contrato-firmado.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\nContrato firmado por correo\n%%EOF') },
    { name: 'anexo-alcance.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\nAnexo de alcance acordado\n%%EOF') },
  ];
}

function newClientScenario() {
  return { name: 'Cliente Firma Correo', email: 'firma@example.test', projectName: 'Proyecto Firma Correo' };
}

async function stageCustomDocuments(page) {
  const modal = page.getByTestId('proposal-approval-modal');
  await modal.getByTestId('approval-contract-switch').click();
  await modal.getByTestId('approval-custom-files').setInputFiles(customFiles());
  const rows = modal.getByTestId('approval-custom-document');
  await rows.nth(0).getByRole('textbox', { name: 'Document title', exact: true }).fill('Contrato firmado Atlas');
  await rows.nth(1).getByRole('textbox', { name: 'Document title', exact: true }).fill('Anexo de alcance Atlas');
  await rows.nth(1).getByRole('combobox', { name: 'Document type', exact: true }).selectOption('legal_annex');
}

async function expectAccepted(page) {
  const row = page.getByRole('row').filter({ has: page.getByTestId('proposal-open-71') });
  await expect(row.getByRole('combobox')).toHaveText('Aceptada');
}

async function openApprovalFromEditor(page) {
  await page.goto('/panel', { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'Propuestas', exact: true }).click();
  await page.getByTestId('proposal-open-71').click();
  await expect(page).toHaveURL(/\/panel\/proposals\/71\/edit$/);
  await page.getByTestId('proposal-actions-menu').click();
  await page.getByTestId('proposal-action-approve').click();
  await expect(page.getByTestId('approval-defer')).toBeEnabled();
}

function editorApprovalScenario(kind, contact = {}) {
  const state = buildFixture();
  const client = {
    id: 102, name: 'Cliente Canónico', email: 'canonico@example.test',
    phone: '+573005551212', company: 'Canónica SAS', ...contact,
  };
  const project = { id: 42, name: 'Proyecto Canónico', client_profile_id: client.id, client: { profile_id: client.id } };
  if (kind === 'existing') {
    state.clients.push(client);
    state.projects.push(project);
  }
  return { state, client, project, kind };
}

function expectEditorApprovalSelection(scenario) {
  const payload = scenario.state.submissions[0].payload;
  const expected = {
    existing: {
      client_profile_id: scenario.client.id, project_id: scenario.project.id,
      new_client: undefined, new_project: undefined,
    },
    new: {
      client_profile_id: undefined, project_id: undefined,
      new_client: expect.objectContaining({ name: scenario.client.name, email: scenario.client.email }),
      new_project: expect.objectContaining({ name: scenario.project.name }),
    },
  };
  expect({
    client_profile_id: payload.client_profile_id, project_id: payload.project_id,
    new_client: payload.new_client, new_project: payload.new_project,
  }).toEqual(expected[scenario.kind]);
}

async function openEditorApproval(page) {
  await page.goto('/es-co/panel/proposals/71/edit', { waitUntil: 'domcontentloaded' });
  await expect(page.getByTestId('proposal-record-header')).toContainText('Propuesta Portal Atlas');
  await selectProposalDestination(page, 'general', 'general');
  await page.getByTestId('general-finance-general-discount').fill('17');
  await chooseProposalStatus(page, page.getByRole('combobox', { name: 'Cambiar estado de la propuesta' }), 'Aceptada');
  return page.getByTestId('proposal-approval-modal');
}

async function expectCanonicalProjectData(page, client, project) {
  await selectProposalDestination(page, 'project', 'project-data');
  await expect(page.getByTestId('edit-client-name')).toHaveValue(client.name);
  await expect(page.getByTestId('edit-client-email')).toHaveValue(client.email);
  await expect(page.getByTestId('edit-client-phone')).toHaveValue(client.phone);
  await expect(page.getByTestId('edit-client-company')).toHaveValue(client.company);
  await expect(page.getByTestId('proposal-linked-project')).toHaveText(project.name);
}

const editorApprovalActions = {
  existing: async (page, modal, scenario) => {
    await modal.getByTestId('approval-client').fill(scenario.client.name);
    await page.getByTestId('client-autocomplete-option-102').click();
    await modal.getByRole('radio', { name: 'Seleccionar proyecto existente', exact: true }).check();
    await modal.getByTestId('approval-project').selectOption('42');
  },
  new: async (page, modal, scenario) => {
    await modal.getByTestId('approval-toggle-client').click();
    await modal.getByTestId('approval-new-client-name').fill(scenario.client.name);
    await modal.getByTestId('approval-new-client-email').fill(scenario.client.email);
    await modal.getByTestId('approval-new-client-phone').fill(scenario.client.phone);
    await modal.getByTestId('approval-new-client-company').fill(scenario.client.company);
    await modal.getByTestId('approval-project-name').fill(scenario.project.name);
  },
};

test('inline approval links the selected project only after confirmation', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches the old status PATCH silently creating a project before review.
  const state = buildFixture();
  await mockApproval(page, state);
  await openList(page);
  await openInlineApproval(page);
  await selectExistingProject(page);
  await expect(page.getByTestId('approval-packet-preview')).toContainText('Contrato de producto y servicio Atlas');
  expect(state.submissions).toEqual([]);
  expect(state.otherMutations).toEqual([]);
  await page.getByTestId('approval-confirm').click();
  await expect(page.getByTestId('proposal-approval-modal')).toHaveCount(0);
  await expectAccepted(page);
  expect(state.submissions).toHaveLength(1);
  expect(state.submissions[0].payload).toMatchObject({
    action: 'confirm', accept_proposal: true, client_profile_id: 101, project_id: 41,
    source_hash: SOURCE_HASH, use_proposal_contracts: true, selected_document_ids: [],
  });
  expect(state.submissions[0].payload.new_project).toBeUndefined();
  expect(state.submissions[0].files).toEqual([]);
  await page.reload({ waitUntil: 'domcontentloaded' });
  await expectAccepted(page);
  await expect(page.getByTestId('approval-review-71')).toHaveCount(0);
});

test('cancelled approval preserves the proposal status', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Falla si cancelar aprueba el negocio o aprovisiona un proyecto sin confirmación.
  const state = buildFixture();
  await mockApproval(page, state);
  await openList(page);
  await openInlineApproval(page);
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).click();

  await expect(page.getByTestId('proposal-approval-modal')).toHaveCount(0);
  const row = page.getByRole('row').filter({ has: page.getByTestId('proposal-open-71') });
  await expect(row.getByRole('combobox')).toHaveText('En negociación');
  expect(state.submissions).toEqual([]);
  expect(state.otherMutations).toEqual([]);
  expect(state.proposal.linked_project).toBeNull();
  await chooseProposalStatus(page, row.getByRole('combobox'), 'Aceptada');
  await expect(page.getByTestId('approval-confirm')).toBeEnabled();
});

test('deferring from the list accepts without creating a project', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches the deferred acceptance path provisioning a client or project before review.
  const state = buildFixture();
  await mockApproval(page, state);
  await openList(page);
  await openInlineApproval(page);
  await page.getByTestId('approval-defer').click();

  await expect(page.getByTestId('proposal-approval-modal')).toHaveCount(0);
  await expectAccepted(page);
  await expect(page.getByTestId('approval-review-71')).toHaveCount(1);
  expect(state.submissions).toHaveLength(1);
  expect(state.submissions[0].payload).toEqual({ action: 'defer', accept_proposal: true });
  expect(state.proposal.linked_project).toBeNull();
});

test('deferring from the editor accepts without an implicit project', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches the editor's Approve action bypassing the review-later choice.
  const state = buildFixture();
  await mockApproval(page, state);
  await openApprovalFromEditor(page);
  await page.getByTestId('approval-defer').click();

  await expect(page.getByTestId('proposal-approval-modal')).toHaveCount(0);
  expect(state.submissions).toHaveLength(1);
  expect(state.submissions[0].payload).toEqual({ action: 'defer', accept_proposal: true });
  expect(state.proposal.linked_project).toBeNull();
});

test('only the checked optional annex enters the packet', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches every active annex being silently included when the operator selected one.
  const selected = { id: 701, title: 'Anexo de alcance Atlas' };
  const excluded = { id: 702, title: 'Anexo de soporte Atlas' };
  const state = buildFixture({ optionalDocuments: [selected, excluded] });
  await mockApproval(page, state);
  await openList(page);
  await openInlineApproval(page);
  await selectExistingProject(page);

  const modal = page.getByTestId('proposal-approval-modal');
  await expect(modal.getByTestId('approval-optional-701')).not.toBeChecked();
  await expect(modal.getByTestId('approval-optional-702')).not.toBeChecked();
  await modal.getByTestId('approval-optional-701').check();
  await expect(modal.getByTestId('approval-packet-preview')).toContainText(selected.title);
  await expect(modal.getByTestId('approval-packet-preview')).not.toContainText(excluded.title);
  await page.getByTestId('approval-confirm').click();

  await expect(modal).toHaveCount(0);
  expect(state.submissions[0].payload.selected_document_ids).toEqual([701]);
});

test('approving from the list says whose name the contract is in', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:display'],
}, async ({ page }) => {
  // Falla si aprobar desde la lista, que no trae los datos del contrato, calla que está a nombre de otra persona.
  const state = buildFixture({ signerName: 'Carla Paz' });
  state.clients.push({ id: 102, name: 'Cliente Boreal', email: 'boreal@example.test', phone: '', company: 'Boreal' });
  await mockApproval(page, state);
  await page.goto('/panel', { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'Propuestas', exact: true }).click();
  await openInlineApproval(page);

  const owner = page.getByTestId('approval-contract-owner');
  await expect(owner).toHaveText('The contract is in the name of “Carla Paz”.');

  await page.getByTestId('approval-client').fill('Cliente Boreal');
  await page.getByTestId('client-autocomplete-option-102').click();
  await expect(owner).toContainText('The contract is in the name of “Carla Paz” and goes as it is.');
  expect(state.submissions).toEqual([]);
});

test('a revision restores only its previously selected annexes', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:display'],
}, async ({ page }) => {
  // Catches reopening a pending review with no record of the previously selected annex subset.
  const restored = { id: 701, title: 'Anexo de alcance Atlas' };
  const unselected = { id: 702, title: 'Anexo de soporte Atlas' };
  const state = buildFixture({
    status: 'negotiating',
    confirmed: true,
    optionalDocuments: [restored, unselected],
    selectedDocumentIds: [701],
  });
  await mockApproval(page, state);
  await page.goto('/panel', { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'Propuestas', exact: true }).click();
  await openInlineApproval(page);

  const modal = page.getByTestId('proposal-approval-modal');
  await expect(modal.getByTestId('approval-optional-701')).toBeChecked();
  await expect(modal.getByTestId('approval-optional-702')).not.toBeChecked();
  await expect(modal.getByTestId('approval-packet-preview')).toContainText(restored.title);
  await expect(modal.getByTestId('approval-packet-preview')).not.toContainText(unselected.title);
  expect(state.submissions).toEqual([]);
});

test('custom closure creates the staged client with both uploaded documents', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches lost annexes or original contracts leaking into the custom packet.
  const state = buildFixture();
  const scenario = newClientScenario();
  await mockApproval(page, state);
  await openList(page);
  await openInlineApproval(page);
  const modal = page.getByTestId('proposal-approval-modal');
  await modal.getByTestId('approval-toggle-client').click();
  await modal.getByTestId('approval-new-client-name').fill(scenario.name);
  await modal.getByTestId('approval-new-client-email').fill(scenario.email);
  await modal.getByTestId('approval-project-name').fill(scenario.projectName);
  await stageCustomDocuments(page);
  const packet = modal.getByTestId('approval-packet-preview');
  await expect(packet).toContainText('Commercial details');
  await expect(packet).toContainText('Technical details');
  await expect(packet).toContainText('Contrato firmado Atlas');
  await expect(packet).toContainText('Anexo de alcance Atlas');
  await expect(packet).not.toContainText('Contrato de producto y servicio Atlas');
  expect(state.otherMutations).toEqual([]);
  expect(state.submissions).toEqual([]);
  await page.getByTestId('approval-confirm').click();
  await expect(modal).toHaveCount(0);
  const submission = state.submissions[0];
  expect(submission.payload).toMatchObject({
    action: 'confirm', use_proposal_contracts: false,
    new_client: { name: scenario.name, email: scenario.email },
    new_project: { name: scenario.projectName, state_id: 2 },
    selected_document_ids: [],
    custom_documents: [{ title: 'Contrato firmado Atlas', document_type: 'contract' }, { title: 'Anexo de alcance Atlas', document_type: 'legal_annex' }],
  });
  expect(submission.payload.client_profile_id).toBeUndefined();
  expect(submission.payload.project_id).toBeUndefined();
  expect(submission.files).toEqual(customFiles().map((file) => ({ filename: file.name, content: file.buffer.toString('utf8') })));
  await page.reload({ waitUntil: 'domcontentloaded' });
  await expectAccepted(page);
  await expect(page.getByTestId('approval-review-71')).toHaveCount(0);
});

test('document validation preserves the entered custom packet', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:error'],
}, async ({ page }) => {
  // Catches confirming without custom files or clearing files after a field error.
  const state = buildFixture();
  await mockApproval(page, state, { rejectFirst: { status: 400, body: { custom_documents: ['El anexo debe incluir la firma del cliente.'] } } });
  await openList(page);
  await openInlineApproval(page);
  await selectExistingProject(page);
  const modal = page.getByTestId('proposal-approval-modal');
  await modal.getByTestId('approval-contract-switch').click();
  await page.getByTestId('approval-confirm').click();
  await expect(modal.getByTestId('approval-review-error')).toContainText('Attach at least one valid document.');
  expect(state.submissions).toEqual([]);
  await modal.getByTestId('approval-custom-files').setInputFiles(customFiles());
  await modal.getByTestId('approval-custom-document').nth(1).getByRole('textbox', { name: 'Document title', exact: true }).fill('Anexo firmado pendiente');
  await page.getByTestId('approval-confirm').click();
  await expect(modal.getByTestId('approval-review-error')).toContainText('El anexo debe incluir la firma del cliente.');
  await expect(modal.getByTestId('approval-custom-document')).toHaveCount(2);
  await expect(modal.getByTestId('approval-custom-document').nth(1).getByRole('textbox', { name: 'Document title', exact: true })).toHaveValue('Anexo firmado pendiente');
  await expect(modal.getByTestId('approval-project')).toHaveValue('41');
  await expect(modal.getByTestId('approval-contract-switch')).toHaveAttribute('aria-checked', 'false');
  expect(state.submissions).toHaveLength(1);
  expect(state.proposal.status).toBe('negotiating');
});

test('failed confirmation retries the identical staged packet', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:failure'],
}, async ({ page }) => {
  // Catches a transient server failure replacing the request key or losing uploads.
  const state = buildFixture();
  await mockApproval(page, state, { rejectFirst: { status: 503, body: { detail: 'No se pudo guardar el paquete. Inténtalo de nuevo.' } } });
  await openList(page);
  await openInlineApproval(page);
  const modal = page.getByTestId('proposal-approval-modal');
  await modal.getByTestId('approval-project-name').fill('Proyecto recuperable');
  await stageCustomDocuments(page);
  await page.getByTestId('approval-confirm').click();
  await expect(modal.getByTestId('approval-review-error')).toContainText('No se pudo guardar el paquete. Inténtalo de nuevo.');
  await expect(modal.getByTestId('approval-project-name')).toHaveValue('Proyecto recuperable');
  await expect(modal.getByTestId('approval-custom-document')).toHaveCount(2);
  await page.getByTestId('approval-confirm').click();
  await expect(modal).toHaveCount(0);
  await expectAccepted(page);
  expect(state.submissions).toHaveLength(2);
  expect(state.submissions[1]).toEqual(state.submissions[0]);
  expect(state.submissions[0].payload.request_id).toMatch(/^[a-f0-9-]{36}$/);
  expect(state.otherMutations).toEqual([]);
});

test('review packet is reachable through proposal navigation', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:display'],
}, async ({ page }) => {
  // Catches the pending-review action being hidden for a commercially accepted deal.
  const state = buildFixture({ status: 'accepted' });
  await mockApproval(page, state);
  await page.goto('/panel', { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'Propuestas', exact: true }).click();
  await page.getByTestId('approval-review-71').click();
  const modal = page.getByTestId('proposal-approval-modal');
  await expect(modal.getByTestId('approval-client')).toHaveValue('Cliente Atlas');
  await expect(modal).toContainText('5,000,000 COP');
  await expect(modal.getByTestId('approval-packet-preview')).toContainText('Contrato de producto y servicio Atlas');
  await expect(modal.getByTestId('approval-packet-preview')).toContainText('Technical details');
  expect(state.submissions).toEqual([]);
});

for (const kind of ['existing', 'new']) {
  test(`editor immediately shows the ${kind} canonical client after approval (PA-244)`, {
    tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // Catches a frozen approval snapshot surviving until reload or clearing an unrelated draft.
    const scenario = editorApprovalScenario(kind);
    await mockApproval(page, scenario.state);
    const modal = await openEditorApproval(page);
    await editorApprovalActions[kind](page, modal, scenario);
    await page.getByTestId('approval-confirm').click();
    await expect(modal).toHaveCount(0);
    expectEditorApprovalSelection(scenario);
    await expect(page.getByTestId('general-finance-general-discount')).toHaveValue('17');
    await expectCanonicalProjectData(page, scenario.client, scenario.project);
    page.once('dialog', (dialog) => dialog.accept());
    await page.reload({ waitUntil: 'domcontentloaded' });
    await expectCanonicalProjectData(page, scenario.client, scenario.project);
  });
}

for (const kind of ['existing', 'new']) {
  test(`editor lets go of the previous contact when the ${kind} approved client has no email`, {
    tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // Catches the editor saying, until reload, that the proposal still writes to the client that had it.
    const scenario = editorApprovalScenario(kind, { email: '', phone: '', company: '' });
    await mockApproval(page, scenario.state);
    const modal = await openEditorApproval(page);
    await editorApprovalActions[kind](page, modal, scenario);
    await page.getByTestId('approval-confirm').click();
    await expect(modal).toHaveCount(0);

    expectEditorApprovalSelection(scenario);
    await expectCanonicalProjectData(page, scenario.client, scenario.project);
    await expect(page.getByText('las automatizaciones de correo están pausadas')).toBeVisible();
  });
}

test('editor keeps in sight the address of a proposal whose approved client has no email', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches the approval hiding until reload where the mail of the proposal goes, or a linked project showing the made-up address.
  const state = buildFixture();
  Object.assign(state.client, { email: 'cliente_101@temp.example.com', is_email_placeholder: true });
  const shown = { ...state.client, email: 'atlas@example.test' };
  await mockApproval(page, state);
  const modal = await openEditorApproval(page);
  await modal.getByRole('radio', { name: 'Seleccionar proyecto existente', exact: true }).check();
  await modal.getByTestId('approval-project').selectOption('41');
  await page.getByTestId('approval-confirm').click();
  await expect(modal).toHaveCount(0);

  const notice = page.getByText('los correos de esta propuesta van a atlas@example.test.');
  await expectCanonicalProjectData(page, shown, state.project);
  await expect(notice).toBeVisible();
  page.once('dialog', (dialog) => dialog.accept());
  await page.reload({ waitUntil: 'domcontentloaded' });
  await expectCanonicalProjectData(page, shown, state.project);
  await expect(notice).toBeVisible();
});

test('retrying a confirmed closure keeps an unsaved client phone edit (PA-244)', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Catches a retry rehydrating the editor and discarding an unrelated client draft.
  const state = buildFixture({ status: 'accepted', confirmed: true });
  const canonical = { id: 102, name: 'Cliente Canónico', email: 'canonico@example.test', phone: '+573005551212', company: 'Canónica SAS' };
  state.draftClient = canonical;
  Object.assign(state.proposal, {
    client: canonical, client_name: canonical.name, client_email: canonical.email,
    client_phone: canonical.phone, project_review_required: true,
  });
  await mockApproval(page, state);
  await page.goto('/es-co/panel/proposals/71/edit', { waitUntil: 'domcontentloaded' });
  await selectProposalDestination(page, 'project', 'project-data');
  await page.getByTestId('edit-client-phone').fill('+573009998877');
  await page.getByTestId('approval-review-71').click();
  await page.getByTestId('approval-retry').click();
  await expect(page.getByTestId('proposal-approval-modal')).toHaveCount(0);
  await expect(page.getByTestId('edit-client-phone')).toHaveValue('+573009998877');
});

for (const alias of ['compact', 'portrait']) {
  test.describe(`approval modal at ${alias}`, () => {
    test.use(viewportUse(alias));

    test('Escape discards staged documents without changing the pending approval', {
      tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success', `@viewport:${alias}`],
    }, async ({ page }) => {
      // quality: allow-duplicate (per-viewport contract: approval Escape and overflow at compact/portrait)
      // Catches cancel persisting staged files or returning focus to a detached control.
      const state = buildFixture({ status: 'accepted' });
      await mockApproval(page, state);
      await openList(page);
      const opener = page.getByTestId('approval-review-71');
      await opener.click();
      const modal = page.getByTestId('proposal-approval-modal');
      await expect(page.getByTestId('approval-confirm')).toBeEnabled();
      await stageCustomDocuments(page);
      await expect(modal.getByTestId('approval-custom-document')).toHaveCount(2);
      await expect.poll(() => page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
      // Each staged document keeps its title and type on one line from portrait up.
      const annex = modal.getByTestId('approval-custom-document').nth(1);
      await expectCompactModal(page.getByRole('dialog'), page.viewportSize(), {
        lines: [{
          fields: [
            annex.getByRole('textbox', { name: 'Document title', exact: true }),
            annex.getByRole('combobox', { name: 'Document type', exact: true }),
          ],
          maxWidth: 600,
        }],
      });
      await page.keyboard.press('Escape');
      await expect(modal).toHaveCount(0);
      await expect(opener).toBeFocused();
      expect(state.submissions).toEqual([]);
      expect(state.otherMutations).toEqual([]);
      await opener.click();
      await expect(page.getByTestId('approval-confirm')).toBeEnabled();
      await expect(modal.getByTestId('approval-contract-switch')).toHaveAttribute('aria-checked', 'true');
      await expect(modal.getByTestId('approval-custom-document')).toHaveCount(0);
      expect(state.proposal.status).toBe('accepted');
      expect(state.proposal.linked_project).toBeNull();
    });
  });
}


test('completed pending review returns mouse focus to the same proposal (PA-260)', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  // Review is removed after confirmation; BODY is not a coherent return destination.
  const state = buildFixture({ status: 'accepted' });
  const scenario = newClientScenario();
  await mockApproval(page, state);
  await openList(page);
  await page.getByTestId('approval-review-71').click();
  const modal = page.getByTestId('proposal-approval-modal');
  await modal.getByTestId('approval-toggle-client').click();
  await modal.getByTestId('approval-new-client-name').fill(scenario.name);
  await modal.getByTestId('approval-new-client-email').fill(scenario.email);
  await modal.getByTestId('approval-project-name').fill(scenario.projectName);

  await page.getByTestId('approval-confirm').click();

  await expect(modal).toHaveCount(0);
  await expect(page.getByTestId('approval-review-71')).toHaveCount(0);
  await expect(page.getByTestId('proposal-open-71')).toBeFocused();
  expect(await page.getByTestId('proposal-open-71').evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe('none');
  expect(state.submissions).toHaveLength(1);
  expect(state.submissions[0].payload.new_client.name).toBe(scenario.name);
  expect(state.submissions[0].payload.new_project.name).toBe(scenario.projectName);
  expect(state.otherMutations).toEqual([]);
});

test('cancelled review returns mouse focus to Review (PA-260)', {
  tag: ['@flow:admin-proposal-approval', '@module:admin', '@role:admin', '@outcome:success'],
}, async ({ page }) => {
  const state = buildFixture({ status: 'accepted' });
  await mockApproval(page, state);
  await openList(page);
  const opener = page.getByTestId('approval-review-71');
  await opener.click();

  await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).click();

  await expect(page.getByTestId('proposal-approval-modal')).toHaveCount(0);
  await expect(opener).toBeFocused();
  expect(state.submissions).toEqual([]);
});
