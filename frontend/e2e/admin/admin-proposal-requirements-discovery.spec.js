/**
 * The team writes the discovery case by case, edits its test data and knows what the client already reads.
 *
 * @flow:admin-proposal-requirements-discovery
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { buildProposal, json } from '../helpers/contract-modals.js';
import { ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY } from '../helpers/flow-tags.js';
import { waitForNuxtApp } from '../helpers/navigation.js';
import { selectProposalDestination } from '../helpers/proposal-navigation.js';
import { clientLibrary, delivered, LIBRARY_PROPOSAL, teamLibrary } from '../helpers/requirement-outline.js';
import { PANEL_VIEWPORTS } from '../helpers/viewports.js';

const BASE = `proposals/${LIBRARY_PROPOSAL}/requirements-discovery/`;
const STALE_CASE = { detail: 'Otra persona cambió REQ-002. Revisa cómo quedó antes de guardar.', code: 'stale_case', case: 'REQ-002' };
const STALE = { detail: 'Los datos de prueba cambiaron. Consúltalos de nuevo antes de guardar.', code: 'stale_test_data' };

/** Serve one proposal. `write` answers each attempt to save and may change the library. */
async function openDiscovery(page, { library = teamLibrary(), write } = {}) {
  const state = { library, sent: [] };
  const proposal = buildProposal({ title: 'Biblioteca del Parque', requirements_discovery_available: true });
  await mockApi(page, async ({ apiPath, method, route }) => {
    if (apiPath === 'auth/check/') return json(200, { user: { username: 'admin', is_staff: true } });
    if (apiPath === 'proposals/') return json(200, [proposal]);
    if (apiPath === `proposals/${LIBRARY_PROPOSAL}/detail/`) return json(200, proposal);
    if (apiPath === `${BASE}outline/`) return json(200, route.request().url().includes('view=client') ? clientLibrary() : state.library);
    if (apiPath === `${BASE}test-data/password/`) return json(200, { password: 'Estante*2026*' });
    if (apiPath === BASE && method === 'GET') return json(200, { document: { markdown: '# Biblioteca\n\n### REQ-001 — Buscar un libro\n', revision: 'r1' }, categories_etag: 'c1' });
    if (['POST', 'PATCH'].includes(method) && apiPath.startsWith(BASE)) {
      state.sent.push({ path: apiPath.replace(BASE, ''), body: route.request().postDataJSON() });
      return write ? write(state) : json(200, {});
    }
    return null;
  });
  await page.goto(`/es-co/panel/proposals/${LIBRARY_PROPOSAL}/edit`, { waitUntil: 'domcontentloaded' });
  await waitForNuxtApp(page);
  await selectProposalDestination(page, 'proposal', 'requirements-discovery');
  await expect(page.getByTestId('requirement-outline')).toBeVisible();
  return state;
}

/** The place that shows a requirement whole. */
const caseAt = (page, code) => page.locator(`[data-requirement="${LIBRARY_PROPOSAL}-${code}"]`).first();
const openCase = (page, code) => caseAt(page, code).getByTestId('requirement-toggle').click();

function withReaderData(entries, etag) {
  const library = teamLibrary();
  library.dimensions[0].subcategories[0].test_data = entries;
  return { ...library, test_data_etag: etag };
}

test.describe('Proposal requirements discovery', () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(60_000);
    await setAuthLocalStorage(page, { token: 'e2e-admin-token', userAuth: { id: 8110, role: 'admin', is_staff: true } });
  });

  test('the discovery opens in reading order', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:display'] }, async ({ page }) => {
    // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
    await openDiscovery(page);
    await expect(page.getByTestId('requirement-published')).toHaveText('Nada todavía. Lo verá cuando publiques una entrega.');
    await expect(page.getByRole('link', { name: 'Ir a las entregas de «Biblioteca del Parque»' })).toHaveAttribute('href', /\/platform\/projects\/5\/delivery$/);
    await expect(page.getByTestId('requirement-general-data')).toContainText('https://pruebas.example.test');
    await expect(page.getByRole('heading', { level: 4 })).toHaveText([/Lector/, /Bibliotecario/]);
    await page.getByText('Para revisar en los datos de prueba · 1').click();
    await expect(page.getByTestId('requirement-notices')).toContainText('Escríbelo una sola vez en Roles › Lector.');
  });

  test('a saved datum appears once in its level', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => {
      const [{ entries }] = current.sent.at(-1).body.changes;
      current.library = withReaderData(entries.map((entry, index) => ({ id: `n${index}`, has_password: Boolean(entry.password), ...entry })), 'd2');
      return json(200, { added: 1, updated: 0, removed: 0 });
    } });
    await page.getByRole('button', { name: 'Editar datos de prueba de Lector' }).click();
    const editor = page.getByTestId('requirement-data-editor');
    await editor.getByTestId('requirement-data-add').click();
    const row = editor.getByTestId('requirement-data-row').nth(1);
    await row.getByLabel('Nombre').fill('Dónde');
    await row.getByLabel('Valor').fill('Catálogo › Buscar');
    await editor.getByTestId('requirement-data-save').click();
    await expect(editor).toHaveCount(0);
    await expect(page.locator('[data-node="roles/lector"]').getByTestId('requirement-test-data')).toContainText('Catálogo › Buscar');
    expect(state.sent[0].body).toMatchObject({ if_match: 'd1', changes: [{ category: 'roles', subcategory: 'lector', mode: 'replace' }] });
  });

  test('a new requirement is born inside its group and opens', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => {
      const { title, categories, expected_result: expected } = current.sent.at(-1).body.changes[0];
      const library = teamLibrary();
      library.requirements.push({ ...library.requirements[0], id: 'REQ-004', key: `${LIBRARY_PROPOSAL}-REQ-004`, title, categories, expected_result: expected, test_data: [] });
      library.dimensions[0].subcategories[0].requirements.push(`${LIBRARY_PROPOSAL}-REQ-004`);
      current.library = { ...library, count: 4 };
      return json(200, { added: ['REQ-004'], changed: [], moved: [], withdrawn: [] });
    } });
    await page.getByRole('button', { name: 'Nuevo caso en Lector' }).click();
    const editor = page.getByTestId('requirement-case-editor');
    await editor.getByLabel('Título').fill('Renovar un préstamo');
    // Enter does not send a case that only has its title.
    await editor.getByLabel('Título').press('Enter');
    await editor.getByRole('textbox', { name: 'Paso 1', exact: true }).fill('El lector pulsa «Renovar».');
    await editor.getByLabel('Resultado esperado').fill('Aparece la nueva fecha.');
    await editor.getByTestId('requirement-case-save').click();
    await expect(editor).toHaveCount(0);
    const born = page.locator(`[data-node="roles/lector"] [data-requirement="${LIBRARY_PROPOSAL}-REQ-004"]`);
    await expect(born.getByTestId('requirement-expected')).toContainText('Aparece la nueva fecha.');
    expect(state.sent[0]).toMatchObject({ path: 'cases/', body: { changes: [{
      mode: 'add', after: 'REQ-002', categories: [{ category: 'roles', subcategory: 'lector' }], title: 'Renovar un préstamo',
      workflows: [{ steps: ['El lector pulsa «Renovar».'] }],
    }] } });
    expect(state.sent).toHaveLength(1);
  });

  test('another person changing the same requirement does not lose the draft', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:error'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => {
      if (current.sent.length > 1) return json(200, { added: [], changed: ['REQ-002'], moved: [], withdrawn: [] });
      current.library = teamLibrary();
      Object.assign(current.library.requirements[1], { etag: 'e2', description: 'Otra persona escribió esto.' });
      return json(409, STALE_CASE);
    } });
    await openCase(page, 'REQ-002');
    await page.getByRole('button', { name: 'Editar REQ-002', exact: true }).click();
    const editor = page.getByTestId('requirement-case-editor');
    await editor.getByRole('button', { name: 'Subir el paso 2' }).click();
    await editor.getByTestId('requirement-case-save').click();
    await expect(editor.getByTestId('requirement-case-conflict')).toContainText('Cambió la descripción.');
    await expect(editor.getByRole('textbox', { name: 'Paso 1', exact: true })).toHaveValue('Se guarda su lugar.');
    await editor.getByTestId('requirement-case-overwrite').click();
    await expect(editor).toHaveCount(0);
    expect(state.sent.map(({ body }) => body.changes[0].if_match)).toEqual(['e-REQ-002', 'e2']);
    expect(Object.keys(state.sent[1].body.changes[0]).sort()).toEqual(['code', 'if_match', 'mode', 'workflows']);
  });

  test('withdrawing a requirement says what leaves with it', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => {
      if (!current.sent.at(-1).body.confirm) {
        return json(409, { code: 'cases_confirmation_required', preview_hash: 'h1', preview: { withdrawn: [{ req_id: 'REQ-003', title: 'Prestar un ejemplar', test_data: 2 }] } });
      }
      const library = teamLibrary();
      library.requirements.pop();
      library.dimensions[0].subcategories[1].requirements = [];
      current.library = { ...library, count: 2 };
      return json(200, { added: [], changed: [], moved: [], withdrawn: ['REQ-003'] });
    } });
    await openCase(page, 'REQ-003');
    await page.getByRole('button', { name: 'Retirar REQ-003' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toContainText('«Prestar un ejemplar» sale del levantamiento, con sus 2 datos de prueba.');
    await dialog.getByRole('button', { name: 'Retirar', exact: true }).click();
    await expect(page.locator(`[data-requirement="${LIBRARY_PROPOSAL}-REQ-003"]`)).toHaveCount(0);
    expect(state.sent[1].body).toMatchObject({ confirm: true, preview_hash: 'h1' });
    await expect(page.getByRole('button', { name: 'Nuevo caso', exact: true })).toBeFocused();
  });

  test('a requirement points to the account it is tested with', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: () => json(200, {}) });
    await openCase(page, 'REQ-002');
    await expect(caseAt(page, 'REQ-002').getByTestId('requirement-used-data')).toContainText('ana.ruiz@example.test');
    await openCase(page, 'REQ-003');
    await page.getByRole('button', { name: 'Elegir los datos que usa REQ-003' }).click();
    const editor = page.getByTestId('requirement-used-editor');
    await editor.getByRole('checkbox', { name: /Ana Ruiz/ }).check();
    await editor.getByTestId('requirement-used-save').click();
    await expect(editor).toHaveCount(0);
    expect(state.sent[0]).toMatchObject({ path: 'test-data/', body: { if_match: 'd1', changes: [{ req_id: 'REQ-003', mode: 'point', ids: ['reader01'] }] } });
  });

  test('each datum to choose has a row of its own at every width', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:display'] }, async ({ page }) => {
    // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
    await openDiscovery(page, { library: withReaderData([
      { id: 'a1', group: 1, label: 'Cuenta', value: '`ana@example.test`', has_password: true }, { id: 'a2', group: 1, label: 'Dónde', value: 'Catálogo', has_password: false },
      { id: 'a3', group: 2, label: 'Sala', value: '2', has_password: false },
    ], 'd1') });
    await openCase(page, 'REQ-003');
    await page.getByRole('button', { name: 'Elegir los datos que usa REQ-003' }).click();
    const boxes = page.getByTestId('requirement-used-level').last().locator('label');
    await expect(boxes).toHaveText([/Cuenta ana@example.test · con contraseña/, /Dónde Catálogo/, /Sala 2/]);
    for (const [name, size] of Object.entries(PANEL_VIEWPORTS)) {
      await page.setViewportSize(size);
      const below = await boxes.evaluateAll((rows) => rows.slice(1).map((row, index) => row.getBoundingClientRect().top >= rows[index].getBoundingClientRect().bottom));
      expect(below, name).toEqual([true, true]);
    }
  });

  // La firma cierra los textos que no son casos. Un caso sin aprobar se puede corregir.
  test('a signed discovery still corrects what nobody approved', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:display'] }, async ({ page }) => {
    // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
    await openDiscovery(page, { library: { ...teamLibrary(), text_locked: true } });
    await expect(page.getByTestId('requirement-signed')).toContainText('firmado o anexo a un contrato');
    await openCase(page, 'REQ-002');
    await expect(page.getByRole('button', { name: 'Editar REQ-002', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Elegir los datos que usa REQ-002' })).toBeVisible();
  });

  test('the preview shows what the client would read without any way to edit it', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:display'] }, async ({ page }) => {
    // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
    await openDiscovery(page);
    await page.getByRole('switch', { name: 'Vista del cliente' }).click();
    await expect(page.getByRole('button', { name: /^(Editar|Nuevo caso|Agregar)/ })).toHaveCount(0);
    await expect(page.locator('[data-node="roles/lector"]')).toContainText('Reservar un libro prestado');
  });

  // Lo aprobado sólo cambia con otra versión: su nota es del equipo, y antes de crearla se ve qué va a pasar.
  test('an approved requirement is replaced by another version with its note', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'] }, async ({ page }) => {
    const detail = 'REQ-001 está aprobado. La versión 2 lo reemplaza, vuelve a «En revisión» y el cliente la verá en cuanto se cree. Revísalo y confirma.';
    const state = await openDiscovery(page, { library: delivered(teamLibrary(), { team: true }), write: (current) => (
      current.sent.at(-1).body.confirm ? json(200, { req_id: 'REQ-001', version: 2 }) : json(409, { code: 'cases_confirmation_required', detail, preview_hash: 'h1', preview: {} })) });
    await expect(page.getByTestId('requirement-published')).toContainText('3 de 3 casos, publicados en Entregas.');
    await openCase(page, 'REQ-001');
    await expect(caseAt(page, 'REQ-001').getByTestId('requirement-locked')).toContainText('Lo aprobó Nora Díaz');
    await expect(page.getByRole('button', { name: /^(Editar|Retirar) REQ-001$/ })).toHaveCount(0);
    await page.getByRole('button', { name: 'Nueva versión de REQ-001' }).click();
    const editor = page.getByTestId('requirement-case-editor');
    await editor.getByLabel('Por qué cambia').fill('La biblioteca agregó un piso.');
    await editor.getByLabel('Resultado esperado').fill('Aparece el libro con su piso.');
    await editor.getByTestId('requirement-case-save').click();
    await expect(editor.getByTestId('requirement-reach')).toContainText('vuelve a «En revisión»');
    await editor.getByRole('button', { name: 'Crear la versión nueva' }).click();
    await expect(editor).toHaveCount(0);
    expect(state.sent[1]).toMatchObject({ path: 'versions/', body: { code: 'REQ-001', if_match: 'e-REQ-001', confirm: true, preview_hash: 'h1',
      change_note: 'La biblioteca agregó un piso.', content: { expected_result: 'Aparece el libro con su piso.' } } });
  });

  test('a document says what it changes before replacing the discovery', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => json(200, current.sent.length > 1 ? { notices: [], notes_added: [] } : { valid: true, diagnostics: [], changes: {
      added: [{ req_id: 'REQ-004', title: 'Renovar un préstamo' }], returned: [], changed: [], withdrawn: [{ req_id: 'REQ-003', title: 'Prestar un ejemplar', approved: false }], moved: [], texts: false, signed: false } }) });
    await page.getByTestId('proposal-discovery-document').click();
    await page.getByRole('button', { name: 'Reemplazar con un documento' }).click();
    const dialog = page.getByTestId('requirement-document-replace');
    await dialog.getByRole('textbox', { name: /^Documento/ }).fill('### REQ-004 — Renovar un préstamo');
    await dialog.getByRole('button', { name: 'Ver qué cambia' }).click();
    await expect(dialog.getByRole('heading', { level: 3 })).toHaveText(['Entran · 1', 'Se retiran · 1']);
    expect(state.sent.map(({ path }) => path)).toEqual(['validate/']);
    await dialog.getByRole('button', { name: 'Reemplazar', exact: true }).click();
    await expect(dialog).toHaveCount(0);
    expect(state.sent[1]).toEqual({ path: '', body: { schema_version: 1, markdown: '### REQ-004 — Renovar un préstamo', revision: 'r1', categories_etag: 'c1' } });
  });

  test('a conflict keeps the draft beside the current data', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:error'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => {
      if (current.sent.length > 1) return json(200, {});
      current.library = withReaderData([{ id: 'other1', group: 1, label: 'Cuenta', value: 'Sara Gil', has_password: false }], 'd2');
      return json(409, STALE);
    } });
    await page.getByRole('button', { name: 'Editar datos de prueba de Lector' }).click();
    const editor = page.getByTestId('requirement-data-editor');
    await editor.getByLabel('Valor').fill('Leo Paz');
    await editor.getByTestId('requirement-data-save').click();
    await expect(editor.getByTestId('requirement-data-conflict')).toContainText('Sara Gil');
    await expect(editor.getByLabel('Valor')).toHaveValue('Leo Paz');
    await editor.getByTestId('requirement-data-overwrite').click();
    await expect(editor).toHaveCount(0);
    expect(state.sent.map(({ body }) => body.if_match)).toEqual(['d1', 'd2']);
  });

  test('the current data can be edited at once after a conflict', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:error'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => {
      if (current.sent.length > 1) return json(200, {});
      current.library = withReaderData([{ id: 'other1', group: 1, label: 'Cuenta', value: 'Sara Gil', has_password: false }], 'd2');
      return json(409, STALE);
    } });
    await page.getByRole('button', { name: 'Editar datos de prueba de Lector' }).click();
    const editor = page.getByTestId('requirement-data-editor');
    await editor.getByTestId('requirement-data-save').click();
    await editor.getByTestId('requirement-data-take-current').click();
    await expect(editor.getByTestId('requirement-data-conflict')).toHaveCount(0);
    await editor.getByLabel('Valor').fill('Sara Gil, sala infantil');
    await editor.getByTestId('requirement-data-save').click();
    await expect(editor).toHaveCount(0);
    expect(state.sent.map(({ body }) => body.if_match)).toEqual(['d1', 'd2']);
  });

  test('a failed save keeps the draft for the same attempt', { tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:failure'] }, async ({ page }) => {
    const state = await openDiscovery(page, { write: (current) => (current.sent.length > 1 ? json(200, {}) : json(500, {})) });
    await page.getByRole('button', { name: 'Agregar datos de prueba a Bibliotecario' }).click();
    const editor = page.getByTestId('requirement-data-editor');
    await editor.getByTestId('requirement-data-add').click();
    await editor.getByLabel('Valor').fill('Nora Díaz');
    await editor.getByTestId('requirement-data-save').click();
    await expect(editor.getByRole('alert')).toContainText('Vuelve a intentarlo');
    await expect(editor.getByLabel('Valor')).toHaveValue('Nora Díaz');
    await editor.getByTestId('requirement-data-save').click();
    await expect(editor).toHaveCount(0);
    expect(state.sent[1].body.request_id).toBe(state.sent[0].body.request_id);
  });
});
