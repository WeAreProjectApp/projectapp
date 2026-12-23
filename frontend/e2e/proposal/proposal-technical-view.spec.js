/**
 * Public proposal technical view mode (?mode=technical).
 *
 * @flow:proposal-technical-view
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PROPOSAL_TECHNICAL_VIEW } from '../helpers/flow-tags.js';
import { VIEWPORTS } from '../helpers/viewports.js';

const MOCK_UUID = 'ea111111-1111-1111-1111-111111111111';

const mockProposal = {
  id: 901,
  uuid: MOCK_UUID,
  title: 'Technical View Test',
  client_name: 'Tech Client',
  client_email: 'tech@test.com',
  language: 'es',
  status: 'sent',
  total_investment: '5000000',
  currency: 'COP',
  view_count: 0,
  has_confirmed_module_selection: true,
  sent_at: '2026-01-01T00:00:00Z',
  expires_at: null,
  selected_modules: [],
  sections: [
    {
      id: 9101,
      section_type: 'technical_document',
      title: 'Detalle técnico',
      order: 0,
      is_enabled: true,
      is_wide_panel: true,
      content_json: {
        purpose: 'E2E propósito detalle técnico',
        stack: [{ layer: 'App', technology: 'Vue', rationale: 'SPA' }],
        epics: [
          {
            epicKey: 'e2e-epic',
            title: 'Módulo E2E',
            requirements: [
              { title: 'Req siempre visible', description: 'E2E base scope' },
              {
                title: 'Req módulo oculto',
                description: 'E2E linked hidden when module not selected',
                linked_module_ids: ['module-hidden-e2e'],
              },
            ],
          },
        ],
      },
    },
    {
      id: 9102,
      section_type: 'final_note',
      title: 'Nota final',
      order: 1,
      is_enabled: true,
      is_wide_panel: false,
      content_json: {
        validityMessage: 'Validez',
        thankYouMessage: 'Gracias',
      },
    },
  ],
  requirement_groups: [],
};

function buildMockHandler(proposal = mockProposal) {
  return async ({ apiPath }) => {
    if (apiPath === `proposals/${MOCK_UUID}/`) {
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(proposal),
      };
    }
    if (apiPath === `proposals/${MOCK_UUID}/record-view/`) {
      return { status: 200, contentType: 'application/json', body: '{}' };
    }
    if (apiPath.includes('/track/')) {
      return { status: 200, contentType: 'application/json', body: '{}' };
    }
    return null;
  };
}

/** One finger going from one side to the other, as a phone reports it. */
async function dragFinger(target, { from, to }) {
  const at = (clientX) => [{ identifier: 0, clientX, clientY: 300 }];
  await target.dispatchEvent('touchstart', { touches: at(from), targetTouches: at(from), changedTouches: at(from) });
  await target.dispatchEvent('touchend', { touches: [], targetTouches: [], changedTouches: at(to) });
}

test.describe('Proposal technical view mode', () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem('proposal_onboarding_seen', 'true');
    });
  });

  test('mode=technical shows technical intro content', {
    tag: [...PROPOSAL_TECHNICAL_VIEW, '@role:guest'],
  }, async ({ page }) => {
    test.setTimeout(60_000);
    await mockApi(page, buildMockHandler());
    await page.goto(`/proposal/${MOCK_UUID}?mode=technical`);
    await page.waitForLoadState('domcontentloaded');
    const technicalSection = page.locator('[data-section-type="technical_document_public"]');
    await expect(technicalSection).toBeVisible({ timeout: 20_000 });
    await expect(technicalSection).toContainText('E2E propósito detalle técnico');
  });

  test('cover index card jumps straight to its section', {
    tag: [...PROPOSAL_TECHNICAL_VIEW, '@role:guest', '@outcome:success'],
  }, async ({ page }) => {
    test.setTimeout(60_000);
    await mockApi(page, buildMockHandler());
    await page.goto(`/proposal/${MOCK_UUID}?mode=technical`);
    await page.waitForLoadState('domcontentloaded');
    await expect(page.locator('[data-section-type="technical_document_public"]')).toBeVisible({ timeout: 20_000 });

    // The cover lists only the sections that carry content, each with its weight.
    const epicsCard = page.locator('[data-testid="tech-index-card"][data-fragment="epics"]');
    await expect(epicsCard).toBeVisible({ timeout: 15_000 });
    await expect(epicsCard).toContainText('Módulos del producto');
    await expect(epicsCard).toContainText('1 módulo');

    // Jumping skips the stack panel that sits between cover and epics.
    await epicsCard.click();
    await expect(page.getByText('E2E base scope')).toBeVisible({ timeout: 10_000 });
  });

  test('mode=technical hides requirement linked to unselected module', {
    tag: [...PROPOSAL_TECHNICAL_VIEW, '@role:guest', '@outcome:display'],
  }, async ({ page }) => {
    test.setTimeout(60_000);
    await mockApi(page, buildMockHandler());
    await page.goto(`/proposal/${MOCK_UUID}?mode=technical`);
    await page.waitForLoadState('domcontentloaded');
    await expect(page.locator('[data-section-type="technical_document_public"]')).toBeVisible({ timeout: 20_000 });
    // Intro panel renders first; epics (requirements text) follow stack (two "next" steps for this mock).
    const navNext = page.getByTestId('nav-next');
    await expect(navNext).toBeVisible({ timeout: 15_000 });
    await navNext.click();
    await navNext.click();
    await expect(page.getByText('E2E base scope')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText('E2E linked hidden when module not selected')).toHaveCount(0);
  });

  test('dragging a wide table on a phone reads it, and dragging elsewhere changes section', {
    // Bug this catches: jumping to the next section while dragging a table to
    // read its last columns.
    tag: [...PROPOSAL_TECHNICAL_VIEW, '@role:guest', '@outcome:success'],
  }, async ({ page }) => {
    test.setTimeout(60_000);
    const [technical, closing] = mockProposal.sections;
    await page.setViewportSize(VIEWPORTS.compact);
    await mockApi(page, buildMockHandler({
      ...mockProposal,
      sections: [{
        ...technical,
        content_json: {
          ...technical.content_json,
          integrations: {
            included: [{
              service: 'Pasarela de pagos', provider: 'Wompi', connection: 'Servicio con notificaciones',
              dataExchange: 'Transacciones y comprobantes', accountOwner: 'Administrada por el cliente',
            }],
          },
          environments: [{ name: 'Producción', purpose: 'Uso real' }],
          security: [{ aspect: 'Acceso', implementation: 'Doble factor' }],
        },
      }, closing],
    }));
    await page.goto(`/proposal/${MOCK_UUID}?mode=technical`);
    await page.locator('[data-testid="tech-index-card"][data-fragment="integrations"]').click({ timeout: 20_000 });
    const integrations = page.getByRole('heading', { name: 'Integraciones', exact: true });
    await expect(integrations).toBeVisible({ timeout: 10_000 });
    const table = page.getByRole('table');
    expect(await table.evaluate((element) => element.scrollWidth - element.parentElement.clientWidth)).toBeGreaterThan(1);

    await dragFinger(table.getByRole('cell', { name: 'Pasarela de pagos' }), { from: 320, to: 120 });
    // Were the table to change section, this second drag would land one further on.
    await dragFinger(integrations, { from: 320, to: 120 });

    await expect(page.getByRole('heading', { name: 'Ambientes', exact: true })).toBeVisible();
    await expect(integrations).toHaveCount(0);
  });
});
