/**
 * E2E tests for admin proposal edit flow.
 *
 * Covers: page heading, tab rendering, and grouped proposal editor fields.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { selectProposalDestination } from '../helpers/proposal-navigation.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_PROPOSAL_EDIT } from '../helpers/flow-tags.js';

const PROPOSAL_ID = 1;

const mockProposal = {
  id: PROPOSAL_ID,
  uuid: '11111111-1111-1111-1111-111111111111',
  title: 'Propuesta E2E',
  client_name: 'Cliente Edit E2E',
  client_email: 'edit@e2e.com',
  client_phone: '+573001234567',
  status: 'draft',
  language: 'es',
  total_investment: '5000000',
  currency: 'COP',
  view_count: 0,
  heat_score: 5,
  sent_at: null,
  is_active: true,
  created_at: '2026-01-01T12:00:00Z',
  sections: [],
  requirement_groups: [],
};

function buildMockHandler() {
  return async ({ apiPath }) => {
    if (apiPath === 'auth/check/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
    }
    if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposal) };
    }
    if (apiPath === 'proposals/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProposal]) };
    }
    return null;
  };
}

const baseTechnicalContent = {
  purpose: 'Definir el alcance técnico del proyecto y sus decisiones principales.',
  stack: [{ layer: 'Frontend', technology: 'Nuxt 3', rationale: 'SSR y DX' }],
  architecture: {
    summary: 'Arquitectura por capas con separación entre panel, APIs y vista pública.',
    patterns: [],
    diagramNote: 'Diagrama disponible en el anexo interno.',
  },
  dataModel: {
    summary: 'Modelo basado en propuestas, secciones y documentos asociados.',
    relationships: 'Una propuesta tiene muchas secciones y documentos.',
    entities: [],
  },
  growthReadiness: { summary: 'Preparado para crecer por módulos.', strategies: [] },
  epics: [
    {
      epicKey: 'portal-cliente',
      title: 'Portal del cliente',
      description: 'Panel principal para administrar contenido y seguimiento.',
      linked_module_ids: [],
      requirements: [
        {
          flowKey: 'panel-inicio',
          title: 'Dashboard inicial',
          priority: 'high',
          description: 'Resumen general del estado del proyecto.',
          configuration: 'Visible para administradores y editores.',
          usageFlow: 'Login -> Dashboard -> Navegación por módulos',
          linked_module_ids: [],
        },
      ],
    },
  ],
  apiSummary: 'La API se organiza por dominios del negocio.',
  apiDomains: [],
  integrations: { included: [], excluded: [], notes: 'SMTP\nAnalytics' },
  environmentsNote: 'Staging y producción separados.',
  environments: [],
  security: [],
  performanceQuality: { metrics: [], practices: [] },
  backupsNote: 'Backups diarios con retención semanal.',
  quality: { dimensions: [], testTypes: [], criticalFlowsNote: 'Validar login, dashboard y subida de archivos.' },
  decisions: [],
};

const baseExportJson = {
  general: { clientName: 'Client' },
  executiveSummary: { title: 'Resumen' },
  contextDiagnostic: { title: 'Diagnóstico' },
  conversionStrategy: { title: 'Estrategia' },
  designUX: { title: 'Diseño UX' },
  creativeSupport: { title: 'Acompañamiento' },
  developmentStages: { title: 'Etapas' },
  processMethodology: { title: 'Metodología' },
  functionalRequirements: { title: 'Requerimientos' },
  timeline: { title: 'Cronograma' },
  investment: { title: 'Inversión', totalInvestment: '5000000', currency: 'COP' },
  proposalSummary: { title: 'Resumen final' },
  finalNote: { title: 'Cierre' },
  nextSteps: { title: 'Siguientes pasos' },
  technicalDocument: baseTechnicalContent,
};

const baseProposal = {
  id: 1,
  uuid: '11111111-1111-1111-1111-111111111111',
  title: 'Edit Test',
  client_name: 'Client',
  client_email: 'client@example.com',
  client_phone: '+57 300 000 0000',
  language: 'es',
  status: 'draft',
  total_investment: 5000000,
  currency: 'COP',
  hosting_percent: 30,
  hosting_discount_semiannual: 20,
  hosting_discount_quarterly: 10,
  discount_percent: 5,
  reminder_days: 10,
  urgency_reminder_days: 15,
  automations_paused: false,
  view_count: 0,
  sent_at: null,
  expires_at: null,
  updated_at: '2026-04-22T10:30:00Z',
  sections: [
    {
      id: 201,
      section_type: 'technical_document',
      title: 'Detalle técnico',
      order: 14,
      is_enabled: true,
      content_json: baseTechnicalContent,
    },
  ],
  requirement_groups: [],
};


test.describe('Admin Proposal Edit', () => {
  test.describe.configure({ timeout: 60_000 });

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8200, role: 'admin', is_staff: true } });
  });

  test('renders proposal title in page heading', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Propuesta E2E')).toBeVisible({ timeout: 20_000 });
  });

  test('renders General and Propuesta navigation tabs', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Propuesta E2E')).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId('proposal-primary-navigation').getByRole('tab', { name: 'General' })).toBeVisible();
    await expect(page.getByTestId('proposal-primary-navigation').getByRole('tab', { name: 'Propuesta' })).toBeVisible();
    await selectProposalDestination(page, 'proposal', 'sections');
    await expect(page.getByTestId('proposal-secondary-navigation').getByRole('tab', { name: 'Secciones' })).toBeVisible();
  });

  test('shows client name field pre-filled in Project Datos', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Propuesta E2E')).toBeVisible({ timeout: 20_000 });
    await selectProposalDestination(page, 'project', 'project-data');
    await expect(page.getByTestId('edit-client-name')).toHaveValue('Cliente Edit E2E');
  });

  test('saves an existing client from General and reads the registered contact after reload', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    const original = { id: 11, name: 'Cuenta Alfa', email: 'alfa@example.com' };
    const replacement = { id: 12, name: 'Cuenta Beta', email: 'beta@example.com', phone: '+573002000001' };
    const pending = { id: 13, name: 'Cuenta Gamma', email: '', is_email_placeholder: true };
    const clients = [original, replacement, pending];
    let saved = { ...mockProposal, client: original, client_email: 'snapshot@example.com' };
    const updates = [];
    const defaultHandler = buildMockHandler();
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'proposals/client-profiles/search/') {
        const query = new URL(route.request().url()).searchParams.get('q')?.toLowerCase() || '';
        const results = clients.filter((client) => client.name.toLowerCase().includes(query));
        return { status: 200, contentType: 'application/json', body: JSON.stringify(results) };
      }
      if (apiPath === 'proposals/1/detail/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(saved) };
      }
      if (apiPath === 'proposals/1/update/' && method === 'PATCH') {
        const payload = route.request().postDataJSON();
        updates.push(payload);
        const client = clients.find(({ id }) => id === payload.client_id);
        if (client) saved = { ...saved, client, client_email: client.email };
        return { status: 200, contentType: 'application/json', body: JSON.stringify(saved) };
      }
      return defaultHandler({ apiPath });
    });
    await page.goto('/es-co/panel/proposals/1/edit', { waitUntil: 'domcontentloaded' });
    const picker = page.getByRole('combobox', { name: 'Cliente', exact: true });
    const contact = page.getByTestId('proposal-general-client-email');
    await expect(contact).toHaveText(original.email, { timeout: 45_000 });

    await picker.fill('Cuenta Beta');
    await page.getByRole('option', { name: /Cuenta Beta/ }).click();
    await expect(contact).toHaveText(replacement.email);
    await page.getByTestId('proposal-edit-submit').click();
    await expect(page.getByText('Propuesta actualizada.')).toBeVisible();
    await page.reload();
    await expect(contact).toHaveText(replacement.email);

    await picker.fill('Cuenta Gamma');
    await page.getByRole('option', { name: /Cuenta Gamma/ }).click();
    await expect(contact).toHaveText('Sin correo registrado');
    await page.getByTestId('proposal-edit-submit').click();
    await expect(page.getByText('Propuesta actualizada.')).toBeVisible();
    await page.reload();
    await expect(contact).toHaveText('Sin correo registrado');

    expect(updates).toEqual([{ client_id: replacement.id }, { client_id: pending.id }]);
  });

  test('shows expiry days number input beside Fecha de expiración field', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Propuesta E2E')).toBeVisible({ timeout: 20_000 });
    await expect(page.locator('input[type="number"][min="1"][max="365"]')).toBeVisible();
  });

  test('shows success toast after saving proposal changes', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposal) };
      }
      if (apiPath === 'proposals/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProposal]) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/update/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposal) };
      }
      return null;
    });
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Propuesta E2E')).toBeVisible({ timeout: 20_000 });
    await page.locator('[data-testid="proposal-edit-submit"]').click();
    await expect(page.getByText('Propuesta actualizada.')).toBeVisible({ timeout: 10_000 });
  });

  test('keeps financial fields in the right column and submits the same payload keys', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    let capturedPayload = null;

    await page.setViewportSize({ width: 1600, height: 1200 });

    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }

      if (apiPath === 'proposals/1/detail/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(baseProposal) };
      }

      if (apiPath === 'proposals/1/update/' && method === 'PATCH') {
        capturedPayload = route.request().postDataJSON();
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ ...baseProposal, ...capturedPayload }),
        };
      }

      return null;
    });

    await page.goto('/es-co/panel/proposals/1/edit');

    const financeSidebar = page.getByTestId('general-finance-sidebar');
    await expect(financeSidebar).toBeVisible();
    await expect(page.getByTestId('general-finance-investment-card')).toBeVisible();
    await expect(page.getByTestId('general-finance-hosting-card')).toBeVisible();
    await expect(page.getByTestId('general-finance-discounts-card')).toBeVisible();

    await financeSidebar.getByTestId('general-finance-total-investment').fill('7500000');
    await financeSidebar.getByTestId('general-finance-currency').selectOption('USD');
    await financeSidebar.getByTestId('general-finance-hosting-percent').fill('35');
    await financeSidebar.getByTestId('general-finance-quarterly-discount').fill('12');
    await financeSidebar.getByTestId('general-finance-semiannual-discount').fill('22');
    await page.getByTestId('general-finance-general-discount').fill('8');

    await page.getByRole('button', { name: 'Guardar Cambios' }).click();

    await expect(page.getByText('Propuesta actualizada.')).toBeVisible();
    expect(capturedPayload).not.toBeNull();
    expect(capturedPayload.total_investment).toBe(7500000);
    expect(capturedPayload.currency).toBe('USD');
    expect(capturedPayload.hosting_percent).toBe(35);
    expect(capturedPayload.hosting_discount_quarterly).toBe(12);
    expect(capturedPayload.hosting_discount_semiannual).toBe(22);
    expect(capturedPayload.discount_percent).toBe(8);
  });

  test('shows JSON stats and aligns textarea heights for proposal and technical JSON views', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }

      if (apiPath === 'proposals/1/detail/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(baseProposal) };
      }

      if (apiPath === 'proposals/1/export-json/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(baseExportJson) };
      }

      return null;
    });

    await page.goto('/es-co/panel/proposals/1/edit');

    await selectProposalDestination(page, 'proposal', 'json');
    await expect(page.getByTestId('proposal-json-stats')).toContainText('Secciones:');
    await expect(page.getByTestId('proposal-json-stats')).toContainText('Progreso:');
    await expect(page.getByTestId('proposal-json-stats')).toContainText('Tamaño del JSON:');
    await expect(page.getByTestId('proposal-json-stats')).toContainText('Última actualización:');
    await expect(page.getByTestId('proposal-export-json-textarea')).toHaveAttribute('rows', '18');
    await expect(page.getByTestId('proposal-import-json-textarea')).toHaveAttribute('rows', '18');

    await selectProposalDestination(page, 'proposal', 'technical');
    await expect(page.getByTestId('technical-purpose-textarea')).toBeVisible();
    // Sections are collapsed by default; Módulos del producto mounts on expand.
    await page.getByTestId('technical-section-toggle-epics').click();
    await expect(page.getByTestId('technical-epic-description-textarea').first()).toBeVisible();
    await expect(page.getByTestId('technical-req-description-textarea').first()).toBeVisible();

    await page.getByTestId('technical-json-subtab').click();
    await expect(page.getByTestId('technical-json-stats')).toContainText('Secciones:');
    await expect(page.getByTestId('technical-json-stats')).toContainText('Progreso:');
    await expect(page.getByTestId('technical-json-stats')).toContainText('Tamaño del JSON:');
    await expect(page.getByTestId('technical-json-stats')).toContainText('Última actualización:');
    await expect(page.getByTestId('technical-json-textarea')).toHaveAttribute('rows', '18');
  });

  test('shows an error toast and does not silently drop unsaved changes when the save fails', {
    // Bug this catches: an update failure that silently redirects away or
    // clears the form without telling the admin the save was lost.
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProposal) };
      }
      if (apiPath === 'proposals/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProposal]) };
      }
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        return {
          status: 400,
          contentType: 'application/json',
          body: JSON.stringify({ client_email: ['Ingresa un correo válido.'] }),
        };
      }
      return null;
    });
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Propuesta E2E')).toBeVisible({ timeout: 20_000 });
    await page.locator('[data-testid="proposal-edit-submit"]').click();

    const toast = page.getByRole('alert').filter({ hasText: 'Error al actualizar.' });
    await expect(toast).toBeVisible({ timeout: 10_000 });
    // The admin stays on the edit page — the save failure never redirected away.
    await expect(page).toHaveURL(new RegExp(`/panel/proposals/${PROPOSAL_ID}/edit`));
  });

  test('saves linked_item_ids for required commercial items', {
    tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin'],
  }, async ({ page }) => {
    const proposalWithItems = {
      ...baseProposal,
      sections: [
        {
          id: 200,
          section_type: 'functional_requirements',
          title: 'Requerimientos',
          order: 7,
          is_enabled: true,
          content_json: {
            index: '7',
            title: 'Requerimientos',
            intro: 'Detalle.',
            groups: [{
              id: 'views', icon: '🖥️', title: 'Vistas', description: 'Páginas.',
              items: [
                { icon: '🏠', name: 'Home', description: 'Landing.', id: 'item-views-home' },
                { icon: '📧', name: 'Contacto', description: 'Formulario.', id: 'item-views-contacto' },
              ],
            }],
            additionalModules: [],
          },
        },
        ...baseProposal.sections,
      ],
    };
    let capturedSectionPayload = null;

    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }
      if (apiPath === 'proposals/1/detail/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(proposalWithItems) };
      }
      if (apiPath === 'proposals/sections/201/update/' && method === 'PATCH') {
        capturedSectionPayload = route.request().postDataJSON();
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            section: { ...proposalWithItems.sections[1], ...capturedSectionPayload },
          }),
        };
      }
      return null;
    });

    await page.goto('/es-co/panel/proposals/1/edit', { waitUntil: 'domcontentloaded' });
    await expect(page.getByText('Edit Test')).toBeVisible({ timeout: 20_000 });

    await selectProposalDestination(page, 'proposal', 'technical');
    // Sections are collapsed by default; expand the modules, then open the
    // requirement's link disclosure that now wraps the checkbox grids.
    await page.getByTestId('technical-section-toggle-epics').click();
    await expect(page.getByTestId('technical-req-description-textarea').first()).toBeVisible();
    await page.getByTestId('technical-req-links-toggle').first().click();

    // The commercial-item link block lists the FR items grouped by card
    const itemLinks = page.getByTestId('technical-req-item-links').first();
    await expect(itemLinks).toBeVisible();
    await expect(itemLinks).toContainText('Vistas');
    await expect(itemLinks).toContainText('Home');

    // Every included item must be traced before the technical document can save.
    await itemLinks.getByRole('checkbox', { name: 'Home' }).check();
    await itemLinks.getByRole('checkbox', { name: 'Contacto' }).check();
    await page.getByRole('button', { name: /Guardar detalle técnico/ }).click();

    await expect.poll(() => capturedSectionPayload, { timeout: 10_000 }).not.toBeNull();
    const savedReq = capturedSectionPayload.content_json.epics[0].requirements[0];
    expect(savedReq.linked_item_ids).toEqual(['item-views-home', 'item-views-contacto']);
  });

  for (const scenario of [
    { name: 'expired proposal', zone: 'America/Bogota', now: '2026-11-07T04:41:00-05:00', expiresAt: '2026-10-15T19:30:00-05:00', expected: '2026-11-14T19:30' },
    { name: 'future proposal', zone: 'America/Bogota', now: '2026-11-07T04:41:00-05:00', expiresAt: '2026-11-10T19:30:00-05:00', expected: '2026-11-14T19:30' },
    { name: 'year boundary', zone: 'UTC', now: '2026-12-28T23:59:00Z', expiresAt: '2026-12-20T19:30:00Z', expected: '2027-01-04T19:30' },
    { name: 'daylight saving boundary', zone: 'America/New_York', now: '2026-03-07T23:59:00-05:00', expiresAt: '2026-03-05T19:30:00-05:00', expected: '2026-03-14T19:30' },
  ]) test.describe(`calendar expiry: ${scenario.name}`, () => {
    test.use({ timezoneId: scenario.zone });

    test('preserves seven calendar days after reopening the proposal', {
      // Bug caught: seven dates became eight days when hour differences were rounded.
      tag: [...ADMIN_PROPOSAL_EDIT, '@role:admin', '@outcome:success'],
    }, async ({ page }) => {
      await page.clock.install({ time: new Date(scenario.now) });
      const state = { proposal: { ...baseProposal, expires_at: scenario.expiresAt } };
      await mockApi(page, async ({ apiPath, method, route }) => {
        if (apiPath === 'auth/check/') return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
        if (apiPath === 'proposals/1/detail/') return { status: 200, contentType: 'application/json', body: JSON.stringify(state.proposal) };
        if (apiPath === 'proposals/1/update/' && method === 'PATCH') {
          state.proposal = { ...state.proposal, ...route.request().postDataJSON() };
          return { status: 200, contentType: 'application/json', body: JSON.stringify(state.proposal) };
        }
        return null;
      });
      await page.goto('/es-co/panel/proposals/1/edit', { waitUntil: 'domcontentloaded' });
      const date = page.getByTestId('proposal-expiry-date');
      const days = page.getByTestId('proposal-expiry-days');
      await expect(date).toHaveValue(/T19:30$/);
      await expect(page.getByTestId('proposal-unsaved-notice')).toHaveCount(0);
      const original = await date.inputValue();
      await days.fill('7');
      await date.click();
      await expect(days).toHaveValue('7');
      await expect(date).toHaveValue(scenario.expected);
      await expect(page.getByTestId('proposal-unsaved-notice')).toBeVisible();
      await date.fill(original);
      await days.click();
      await expect(page.getByTestId('proposal-unsaved-notice')).toHaveCount(0);
      await days.fill('7');
      await page.getByTestId('proposal-edit-submit').click();
      await expect(page.getByTestId('proposal-unsaved-notice')).toHaveCount(0);
      await page.reload({ waitUntil: 'domcontentloaded' });
      await expect(page.getByTestId('proposal-expiry-days')).toHaveValue('7');
      await expect(page.getByTestId('proposal-expiry-date')).toHaveValue(scenario.expected);
      await expect(page.getByTestId('proposal-unsaved-notice')).toHaveCount(0);
    });
  });
});
