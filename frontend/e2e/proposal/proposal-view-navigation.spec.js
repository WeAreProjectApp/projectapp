/**
 * E2E tests for proposal section navigation.
 *
 * Covers: ProposalIndex open/close, clicking an index item to navigate,
 * ProposalIndex hidden when nav-side--left should be visible,
 * keyboard-style prev/next cycling through all sections.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { VIEWPORTS } from '../helpers/viewports.js';
import { PROPOSAL_VIEW_NAVIGATION } from '../helpers/flow-tags.js';

const MOCK_UUID = 'cccccccc-cccc-cccc-cccc-cccccccccccc';

const mockProposalMultiSection = {
  id: 5,
  uuid: MOCK_UUID,
  title: 'Multi Section Navigation Test',
  client_name: 'Nav Client',
  status: 'sent',
  language: 'es',
  total_investment: '8000000',
  currency: 'COP',
  sections: [
    {
      id: 51,
      section_type: 'greeting',
      title: '👋 Bienvenido',
      order: 0,
      is_enabled: true,
      content_json: { clientName: 'Nav Client', inspirationalQuote: 'Move fast.' },
    },
    {
      id: 52,
      section_type: 'executive_summary',
      title: '🧾 Resumen Ejecutivo',
      order: 1,
      is_enabled: true,
      content_json: {
        index: '1',
        title: 'Resumen ejecutivo',
        paragraphs: ['Solución a medida.'],
        highlightsTitle: 'Incluye',
        highlights: ['Diseño UX'],
      },
    },
    {
      id: 53,
      section_type: 'context_diagnostic',
      title: '🧩 Contexto',
      order: 2,
      is_enabled: true,
      content_json: {
        index: '2',
        title: 'Contexto',
        paragraphs: ['El cliente busca crecer.'],
        issuesTitle: 'Desafíos',
        issues: ['Poca visibilidad'],
        opportunityTitle: 'Oportunidad',
        opportunity: 'Digitalización.',
      },
    },
  ],
  requirement_groups: [],
};

function buildMockHandler(proposal = mockProposalMultiSection) {
  return async ({ apiPath }) => {
    if (apiPath === `proposals/${MOCK_UUID}/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(proposal) };
    }
    return null;
  };
}

async function openProposal(page) {
  await page.goto(`/es-co/proposal/${MOCK_UUID}?mode=detailed`, { waitUntil: 'domcontentloaded' });
  await expect(page.getByTestId('index-toggle')).toBeVisible({ timeout: 45_000 });
}

test.describe('Proposal View Navigation', () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript((_uuid) => {
      localStorage.setItem('proposal_onboarding_seen', 'true');
    }, MOCK_UUID);
  });

  test('reserves space for proposal navigation across viewport sizes', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    const cardText = 'Cada tarjeta describe qué puede hacer el equipo con la propuesta durante la conversión.';
    const strategy = {
      id: 54,
      section_type: 'conversion_strategy',
      title: 'Enfoque propuesto',
      order: 1,
      is_enabled: true,
      content_json: {
        title: 'Enfoque propuesto',
        intro: cardText,
        steps: Array.from({ length: 14 }, (_, index) => ({
          title: `Estrategia ${index + 1}`,
          bullets: [cardText, cardText],
        })),
      },
    };
    await page.setViewportSize(VIEWPORTS.compact);
    await mockApi(page, buildMockHandler({
      ...mockProposalMultiSection,
      sections: [mockProposalMultiSection.sections[0], strategy],
    }));
    await openProposal(page);

    const previous = page.getByTestId('nav-prev');
    const next = page.getByTestId('nav-next');
    const viewport = page.getByTestId('proposal-reading-viewport');
    await expect(previous).toHaveCount(0);
    await expect(next).toHaveAccessibleName('Siguiente');
    await next.click();
    await expect(page.getByRole('heading', { name: 'Enfoque propuesto', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Descargar PDF', exact: true }).click({ trial: true });
    await page.getByTestId('share-proposal-btn').click({ trial: true });
    await viewport.hover();
    await page.mouse.wheel(0, 360);
    await expect.poll(() => viewport.evaluate(element => element.scrollTop)).toBeGreaterThan(100);
    await previous.focus();

    const sizes = [
      [VIEWPORTS.compact, 'bottom'],
      [{ width: 620, height: 899 }, 'bottom'],
      [{ width: 767, height: 899 }, 'bottom'],
      [{ width: 768, height: 899 }, 'bottom'],
      [VIEWPORTS.portrait, 'bottom'],
      [VIEWPORTS.landscape, 'bottom'],
      [{ width: 1279, height: 899 }, 'bottom'],
      [{ width: 1280, height: 899 }, 'side'],
      [VIEWPORTS.desktop, 'side'],
      [VIEWPORTS.wide, 'side'],
    ];
    for (const [size, expectedPlacement] of sizes) {
      await page.setViewportSize(size);
      const region = await viewport.boundingBox();
      const left = await previous.boundingBox();
      const right = await next.boundingBox();
      const placements = {
        bottom: Math.min(left.y, right.y) >= region.y + region.height,
        side: left.x + left.width <= region.x && right.x >= region.x + region.width,
      };
      expect(placements[expectedPlacement], `viewport ${size.width}px`).toBe(true);
      expect(Math.min(left.width, left.height, right.width, right.height)).toBeGreaterThanOrEqual(44);
      expect(left.x).toBeGreaterThanOrEqual(0);
      expect(right.x + right.width).toBeLessThanOrEqual(size.width);
      await expect(previous).toBeFocused();
    }

    await expect.poll(() => viewport.evaluate(element => element.scrollTop)).toBeGreaterThan(100);
    await page.getByRole('button', { name: 'Descargar PDF', exact: true }).click({ trial: true });
    await page.getByTestId('share-proposal-btn').click({ trial: true });
    await previous.press('ArrowRight');
    await expect(next).toHaveCount(0);
    await expect(previous).toBeFocused();
    await expect.poll(() => viewport.evaluate(element => element.scrollTop)).toBe(0);
  });

  test('insets the wide navigation labels from the button edges', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest'],
  }, async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 1280, height: 899 });
    await mockApi(page, buildMockHandler());
    await openProposal(page);

    const previous = page.getByTestId('nav-prev');
    const next = page.getByTestId('nav-next');
    await next.click();
    await expect(page.getByRole('heading', { name: 'Resumen ejecutivo', exact: true })).toBeVisible();
    const viewport = page.getByTestId('proposal-reading-viewport');
    const sizes = [{ width: 1280, height: 899 }, VIEWPORTS.desktop, VIEWPORTS.wide];
    const gaps = [];

    for (const size of sizes) {
      await page.setViewportSize(size);
      const region = await viewport.boundingBox();
      const left = await previous.boundingBox();
      const right = await next.boundingBox();
      expect(left.x + left.width).toBeLessThanOrEqual(region.x);
      expect(right.x).toBeGreaterThanOrEqual(region.x + region.width);

      for (const [button, labelText] of [[previous, 'Anterior'], [next, 'Siguiente']]) {
        const label = button.getByText(labelText, { exact: true });
        await expect(label).toBeVisible();
        const [border, text] = await Promise.all([button.boundingBox(), label.boundingBox()]);
        const startGap = text.x - border.x;
        const endGap = border.x + border.width - text.x - text.width;
        expect(Math.min(startGap, endGap), labelText + ' at ' + size.width + 'px').toBeGreaterThanOrEqual(10);
        gaps.push({ width: size.width, label: labelText, startGap, endGap });
      }
    }

    await page.setViewportSize(sizes[0]);
    await testInfo.attach('wide navigation', { body: await page.screenshot(), contentType: 'image/png' });
    await testInfo.attach('wide label spacing', { body: JSON.stringify(gaps), contentType: 'application/json' });
  });

  test('places compact navigation above the lower actions', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest'],
  }, async ({ page }, testInfo) => {
    const sizes = [{ width: 360, height: 800 }, { width: 768, height: 900 }, { width: 1279, height: 900 }];
    const proposalApi = buildMockHandler();
    await page.setViewportSize(sizes[0]);
    await mockApi(page, request => request.apiPath === `proposals/${MOCK_UUID}/pdf/`
      ? { status: 500, contentType: 'application/json', body: '{}' }
      : proposalApi(request));
    await openProposal(page);

    const previous = page.getByTestId('nav-prev');
    const next = page.getByTestId('nav-next');
    const region = page.getByTestId('proposal-reading-viewport');
    const navigation = page.getByRole('navigation', { name: 'Navegación de secciones' });
    const pdf = page.getByRole('button', { name: 'Descargar PDF', exact: true });
    const whatsapp = page.getByRole('link', { name: 'Contact our web design team via WhatsApp' });
    const utilities = [
      page.getByRole('button', { name: 'Cambiar tema', exact: true }),
      page.getByRole('button', { name: 'Reiniciar tutorial', exact: true }),
      page.getByTestId('share-proposal-btn'),
      pdf,
      whatsapp,
    ];
    const summary = page.getByRole('heading', { name: 'Resumen ejecutivo', exact: true });
    await next.click();
    await expect(summary).toBeVisible();
    await expect(previous).toBeVisible();
    await expect(next).toBeVisible();
    await expect(whatsapp).toHaveCount(1);
    await expect(whatsapp).toHaveAttribute('href', /^https:\/\/wa\.me\/\d+$/);
    await expect(whatsapp).toHaveAttribute('target', '_blank');

    const separation = [];
    for (const size of sizes) {
      await page.setViewportSize(size);
      const reading = await region.boundingBox();
      const arrows = await navigation.boundingBox();
      const actions = await Promise.all(utilities.map(action => action.boundingBox()));
      const verticalGap = Math.min(...actions.map(box => box.y)) - (arrows.y + arrows.height);
      expect(arrows.y).toBeGreaterThanOrEqual(reading.y + reading.height);
      expect(verticalGap, 'space below the arrow row at ' + size.width + 'px').toBeGreaterThanOrEqual(4);

      const ordered = actions.toSorted((first, second) => first.x - second.x);
      for (const [index, box] of ordered.slice(1).entries()) {
        expect(box.x - (ordered[index].x + ordered[index].width)).toBeGreaterThanOrEqual(4);
      }
      separation.push({ width: size.width, arrowRowBottom: arrows.y + arrows.height, actionsTop: arrows.y + arrows.height + verticalGap, verticalGap });
    }

    await page.setViewportSize(sizes[0]);
    await previous.click();
    await expect(previous).toHaveCount(0);
    await next.click();
    await expect(summary).toBeVisible();
    await pdf.click();
    const notice = page.getByRole('status').filter({ hasText: 'No se pudo descargar el PDF.' });
    await expect(notice).toBeVisible();
    const [noticeBox, pdfBox, whatsappBox] = await Promise.all([
      notice.boundingBox(), pdf.boundingBox(), whatsapp.boundingBox(),
    ]);
    expect(noticeBox.y).toBeGreaterThanOrEqual(pdfBox.y + pdfBox.height);
    expect(noticeBox.x + noticeBox.width).toBeLessThan(whatsappBox.x);
    await previous.click();
    await expect(previous).toHaveCount(0);
    await next.click();
    await expect(summary).toBeVisible();

    await testInfo.attach('compact navigation', { body: await page.screenshot(), contentType: 'image/png' });
    await testInfo.attach('compact row spacing', { body: JSON.stringify(separation), contentType: 'application/json' });
  });

  test('clicking ProposalIndex toggle opens the index panel', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    await openProposal(page);

    // Index panel is hidden initially (translate-x-[-120%])
    const indexPanel = page.getByTestId('index-panel');
    await expect(indexPanel).toHaveAttribute('class', /pointer-events-none/);

    // Click toggle to open
    await page.getByTestId('index-toggle').click();

    // Index panel becomes visible
    await expect(indexPanel).toHaveAttribute('class', /pointer-events-auto/, { timeout: 3000 });
  });

  test('clicking an index item navigates to that section', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (el enlace compartido es la entrada pública; el índice se abre y se navega por UI).
    await mockApi(page, buildMockHandler());
    await openProposal(page);

    // Open the index
    await page.getByTestId('index-toggle').click();
    const indexPanel = page.getByTestId('index-panel');
    await expect(indexPanel).toHaveAttribute('class', /pointer-events-auto/, { timeout: 3000 });

    // Click the 3rd item (Contexto) — index item 3
    const thirdItem = indexPanel.getByRole('button').nth(2);
    await thirdItem.click();

    // Index should close after navigation
    await expect(indexPanel).toHaveAttribute('class', /pointer-events-none/, { timeout: 3000 });

    // Previous button should be visible (no longer at first panel)
    await expect(page.getByTestId('nav-prev')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Contexto', exact: true })).toHaveText('Contexto');
  });

  test('ProposalIndex left nav button is hidden when index is open', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    await openProposal(page);

    // First navigate to section 2 so prev button would normally show
    const nextBtn = page.getByTestId('nav-next');
    await expect(nextBtn).toBeVisible();
    await nextBtn.click();

    // Prev button should be visible at section 2
    await expect(page.getByTestId('nav-prev')).toBeVisible({ timeout: 3000 });

    // Open index panel
    await page.getByTestId('index-toggle').click();
    await expect(page.getByTestId('index-panel')).toHaveAttribute('class', /pointer-events-auto/, { timeout: 3000 });

    // The nav-prev button should be hidden when index is open (hideLeft prop)
    await expect(page.getByTestId('nav-prev')).not.toBeVisible();
  });

  test('cycling through all sections reaches the closing panel', {
    tag: [...PROPOSAL_VIEW_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler());
    const proposalReq = page.waitForResponse((r) => r.url().includes(`proposals/${MOCK_UUID}/`));
    await openProposal(page);
    await proposalReq;

    // Mock has 3 sections (greeting, executive_summary, context_diagnostic);
    // the page auto-appends proposal_closing → 4 panels total → 3 nav-next clicks.
    const nextBtn = page.getByTestId('nav-next');
    for (let i = 0; i < 3; i++) {
      await expect(nextBtn).toBeVisible();
      await nextBtn.click();
    }

    // On last panel (proposal_closing), next button is gone
    await expect(nextBtn).not.toBeVisible();

    // Falla si el cierre vuelve a permitir aprobar públicamente sin revisión interna.
    await expect(page.getByRole('button', { name: 'Necesito ajustes', exact: true })).toHaveText('Necesito ajustes');
    await expect(page.getByRole('button', { name: /Acepto la propuesta/i })).toHaveCount(0);
  });
});
