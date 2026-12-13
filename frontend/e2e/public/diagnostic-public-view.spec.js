/**
 * E2E tests for the public-facing Web App Diagnostic view (JSON-section rewrite).
 *
 * Covers:
 * - Initial phase renders sections visible in `initial`/`both` and hides `final`.
 * - Final phase shows all sections including `executive_summary` (visibility=final).
 * - Sidebar index: hamburger toggle opens/closes the floating nav.
 * - Sidebar navigation changes the active section.
 * - Accept/Reject footer posts and swaps to the acceptance confirmation.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { waitForNuxtApp } from '../helpers/navigation.js';
import { DIAGNOSTIC_PUBLIC_VIEW, DIAGNOSTIC_PUBLIC_RESPOND } from '../helpers/flow-tags.js';

/** Dismiss the cover screen introduced by the public redesign. */
async function enterDiagnostic(page) {
  const start = page.getByTestId('diagnostic-start-journey');
  try {
    await start.waitFor({ state: 'visible', timeout: 8000 });
    await start.click();
  } catch (_) { /* cover absent (no sections / states without cover) */ }
  // The onboarding tour starts after the cover; dismiss it so its backdrop
  // does not intercept clicks on the page under test.
  const skip = page.getByRole('button', { name: /omitir|skip/i });
  try {
    await skip.waitFor({ state: 'visible', timeout: 4000 });
    await skip.click();
    await page.getByTestId('diagnostic-onboarding-backdrop').waitFor({ state: 'hidden', timeout: 4000 });
  } catch (_) { /* tour did not start */ }
}


const TEST_UUID = 'dd111111-1111-1111-1111-111111111111';

function buildSection({ id, section_type, title, order, visibility = 'both', content = {} }) {
  return {
    id,
    section_type,
    title,
    order,
    is_enabled: true,
    visibility,
    content_json: { title, ...content },
  };
}

const ALL_SECTIONS = [
  buildSection({ id: 1, section_type: 'purpose', title: 'Propósito', order: 1, visibility: 'both',
    content: { index: '1', paragraphs: ['Intro'], severityLevels: [] } }),
  buildSection({ id: 2, section_type: 'radiography', title: 'Radiografía', order: 2, visibility: 'both',
    content: { index: '2', intro: 'Radiografía', includes: [], classificationRows: [] } }),
  buildSection({ id: 3, section_type: 'categories', title: 'Categorías Evaluadas', order: 3, visibility: 'both',
    content: { index: '3', categories: [] } }),
  buildSection({ id: 4, section_type: 'delivery_structure', title: 'Estructura de la Entrega', order: 4, visibility: 'initial',
    content: { index: '4', blocks: [] } }),
  buildSection({ id: 5, section_type: 'executive_summary', title: 'Resumen Ejecutivo', order: 5, visibility: 'final',
    content: { index: '5', severityCounts: { critico: 0, alto: 0, medio: 0, bajo: 0 }, narrative: '', highlights: [] } }),
  buildSection({ id: 6, section_type: 'cost', title: 'Costo y Formas de Pago', order: 6, visibility: 'both',
    content: { index: '6', paymentDescription: [] } }),
  buildSection({ id: 7, section_type: 'timeline', title: 'Cronograma', order: 7, visibility: 'both',
    content: { index: '7', distribution: [] } }),
  buildSection({ id: 8, section_type: 'scope', title: 'Alcance y Consideraciones', order: 8, visibility: 'both',
    content: { index: '8', considerations: [] } }),
];

function buildPublicDiagnostic({ phase = 'initial', ...overrides } = {}) {
  const allowed = new Set([phase, 'both']);
  const sections = ALL_SECTIONS.filter((s) => allowed.has(s.visibility));
  return {
    uuid: TEST_UUID,
    title: 'Diagnóstico — TechCorp',
    client_name: 'TechCorp',
    status: 'sent',
    can_download_pdf: true,
    language: 'es',
    initial_sent_at: '2026-04-16T10:00:00Z',
    final_sent_at: phase === 'final' ? '2026-04-16T11:00:00Z' : null,
    responded_at: null,
    investment_amount: null,
    currency: 'COP',
    duration_label: '',
    size_category: '',
    sections,
    render_context: { client_name: 'TechCorp', currency: 'COP' },
    ...overrides,
  };
}

async function mockPublicApi(page, diagnostic, { onRespond, slug } = {}) {
  const readPath = slug ? `by-slug/${slug}` : diagnostic.uuid;
  await mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === `diagnostics/public/${readPath}/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(diagnostic) };
    }
    if (apiPath === `diagnostics/public/${TEST_UUID}/track/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ view_count: 1 }) };
    }
    if (apiPath === `diagnostics/public/${TEST_UUID}/track-section/`) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true }) };
    }
    if (apiPath === `diagnostics/public/${TEST_UUID}/respond/` && method === 'POST') {
      if (onRespond) onRespond();
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...diagnostic, status: 'accepted', responded_at: '2026-04-16T12:00:00Z' }),
      };
    }
    return null;
  });
}

function captureTracking(page) {
  const events = [];
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname;
    const target = path.match(/^\/api\/diagnostics\/public\/([^/]+)\/(track|track-section)\/$/);
    if (request.method() === 'POST' && target) {
      events.push({ uuid: target[1], action: target[2], payload: request.postDataJSON() });
    }
  });
  return events;
}

// A document can unload before Playwright receives the intercepted beacon.
async function recordSectionBeacons(page) {
  await page.addInitScript(() => {
    const payloads = new WeakMap();
    const NativeBlob = window.Blob;
    window.Blob = class extends NativeBlob {
      constructor(parts, options) {
        super(parts, options);
        if (options?.type === 'application/json') payloads.set(this, parts[0]);
      }
    };
    const sendBeacon = navigator.sendBeacon.bind(navigator);
    navigator.sendBeacon = (url, body) => {
      if (!String(url).endsWith('/track-section/')) return sendBeacon(url, body);
      const packets = JSON.parse(sessionStorage.getItem('diagnostic-section-beacons') || '[]');
      packets.push({ url, payload: JSON.parse(payloads.get(body)) });
      sessionStorage.setItem('diagnostic-section-beacons', JSON.stringify(packets));
      return true;
    };
  });
}

function sectionBeacons(page) {
  return page.evaluate(() => JSON.parse(sessionStorage.getItem('diagnostic-section-beacons') || '[]'));
}

async function openWithinApp(page, path) {
  await page.evaluate(target => {
    const router = document.getElementById('__nuxt').__vue_app__.config.globalProperties.$router;
    return router.push(target);
  }, path);
}

test.describe('Diagnostic Public View — JSON sections', () => {
  test.setTimeout(60_000);

  test('initial phase renders initial/both sections and hides executive_summary', {
    tag: ['@outcome:display', ...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest', '@responsive:public'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'initial' });
    await mockPublicApi(page, diagnostic);

    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);
    await expect(page.getByTestId('diagnostic-index-toggle')).toBeVisible({ timeout: 15000 });

    // Open sidebar to inspect the section list.
    await page.getByTestId('diagnostic-index-toggle').click();
    await expect(page.getByText('Índice')).toBeVisible();

    // Initial-only and both-visibility sections appear in the sidebar.
    await expect(page.getByRole('button', { name: /Propósito/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Estructura de la Entrega/ })).toBeVisible();
    // Final-only section must NOT be in the DOM at all.
    await expect(page.getByRole('button', { name: /Resumen Ejecutivo/ })).toHaveCount(0);
  });

  test('final phase exposes the executive_summary section', {
    tag: ['@outcome:display', ...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'final' });
    await mockPublicApi(page, diagnostic);

    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);
    await expect(page.getByTestId('diagnostic-index-toggle')).toBeVisible({ timeout: 15000 });

    // Open sidebar to inspect the section list.
    await page.getByTestId('diagnostic-index-toggle').click();
    await expect(page.getByRole('button', { name: /Resumen Ejecutivo/ })).toBeVisible();
    // delivery_structure is initial-only; final phase should not include it.
    await expect(page.getByRole('button', { name: /Estructura de la Entrega/ })).toHaveCount(0);
  });

  test('sidebar toggle opens and closes the index panel', {
    tag: ['@outcome:display', ...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'initial' });
    await mockPublicApi(page, diagnostic);

    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);
    const toggle = page.getByTestId('diagnostic-index-toggle');
    await expect(toggle).toBeVisible({ timeout: 15000 });

    // Sidebar is closed — "Índice" label not in viewport.
    await expect(page.getByText('Índice')).not.toBeInViewport();

    // Open sidebar.
    await toggle.click();
    await expect(page.getByText('Índice')).toBeVisible();

    // Close sidebar by clicking the backdrop overlay (matches UX — toggle is
    // behind the backdrop when open, so real users dismiss via backdrop click).
    await toggle.click({ force: true });
    await expect(page.getByText('Índice')).not.toBeInViewport();
  });

  test('clicking a sidebar item navigates to that section', {
    tag: ['@outcome:display', ...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'initial' });
    await mockPublicApi(page, diagnostic);

    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);
    await expect(page.getByText('Sección 1 de', { exact: false })).toBeVisible({ timeout: 15000 });

    // Open sidebar and click the third section.
    await page.getByTestId('diagnostic-index-toggle').click();
    await expect(page.getByText('Índice')).toBeVisible();
    await page.getByRole('button', { name: /Categorías Evaluadas/ }).click();

    // After click the sidebar closes and section counter advances.
    await expect(page.getByText('Sección 3 de', { exact: false })).toBeVisible();
  });

  test('a hidden or unknown diagnostic shows not found without tracking a visit', {
    // A hidden diagnostic must never start either tracking request.
    tag: [...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest', '@outcome:failure'],
  }, async ({ page }) => {
    const tracking = captureTracking(page);
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === `diagnostics/public/${TEST_UUID}/`) {
        return { status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'Not found.' }) };
      }
      return null;
    });

    // quality: allow-no-interaction (not-found is a terminal load-time state with no further UI affordance — visiting an unknown/expired link IS the flow under test)
    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Diagnóstico no encontrado.')).toBeVisible({ timeout: 15000 });
    // Must NOT fall through to the generic retry-error branch.
    await expect(page.getByTestId('diagnostic-public-error')).toHaveCount(0);
    await expect(page.getByTestId('diagnostic-cover')).toHaveCount(0);
    expect(tracking).toEqual([]);
  });

  test('a failed accept/reject response never falsely shows the accepted state', {
    // A rejected write must never display the accepted state.
    tag: [...DIAGNOSTIC_PUBLIC_RESPOND, '@role:guest', '@outcome:failure'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'final' });
    let respondCalled = false;
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === `diagnostics/public/${TEST_UUID}/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(diagnostic) };
      }
      if (apiPath === `diagnostics/public/${TEST_UUID}/track/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ view_count: 1 }) };
      }
      if (apiPath === `diagnostics/public/${TEST_UUID}/track-section/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true }) };
      }
      if (apiPath === `diagnostics/public/${TEST_UUID}/respond/` && method === 'POST') {
        respondCalled = true;
        return { status: 400, contentType: 'application/json', body: JSON.stringify({ error: 'No se pudo procesar.' }) };
      }
      return null;
    });

    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);

    // The CTA appears at the end of the story: walk to the last section.
    const nextBtn = page.locator('.section-nav').getByRole('button', { name: /siguiente/i });
    while (await nextBtn.isEnabled().catch(() => false)) {
      await nextBtn.click();
    }

    const acceptBtn = page.getByRole('button', { name: /aceptar propuesta/i });
    await expect(acceptBtn).toBeVisible({ timeout: 15000 });
    await acceptBtn.click();
    await page.getByTestId('diagnostic-respond-confirm').click();

    await expect(() => expect(respondCalled).toBe(true)).toPass({ timeout: 5000 });
    // The failure can appear at page level or beside the response controls.
    await expect(
      page.getByTestId('diagnostic-public-error')
        .or(page.getByText(/No pudimos (cargar tu diagnóstico|registrar tu respuesta)/i))
        .first()
    ).toBeVisible({ timeout: 10000 });
    // The accepted-confirmation footer must NOT have swapped in.
    await expect(page.getByText(/Confirmamos tu aceptación/i)).toHaveCount(0);
  });

  test('accepting from a slug posts the decision to the resolved UUID', {
    tag: [...DIAGNOSTIC_PUBLIC_RESPOND, '@role:guest'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'final' });
    const slug = 'cipres-ficticio';
    let respondCalled = false;
    await mockPublicApi(page, diagnostic, { slug, onRespond: () => { respondCalled = true; } });

    await page.goto(`/diagnostic/${slug}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);

    // The CTA appears at the end of the story: walk to the last section.
    const nextBtn = page.locator('.section-nav').getByRole('button', { name: /siguiente/i });
    while (await nextBtn.isEnabled().catch(() => false)) {
      await nextBtn.click();
    }

    await expect(page.getByRole('button', { name: /aceptar propuesta/i })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /aceptar propuesta/i }).click();
    await page.getByTestId('diagnostic-respond-confirm').click();

    await expect(() => expect(respondCalled).toBe(true)).toPass({ timeout: 5000 });
    await expect(page.getByText(/Confirmamos tu aceptación/i)).toContainText(/Confirmamos tu aceptación/i, { timeout: 5000 });
  });


  test('retrying the slug counts one visit after the successful GET', {
    tag: [...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest', '@outcome:success'],
  }, async ({ page }) => {
    const slug = 'pino-ficticio';
    const slugPath = `diagnostics/public/by-slug/${slug}/`;
    const tracking = captureTracking(page);
    let reads = 0;
    let release;
    const ready = new Promise(resolve => { release = resolve; });
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath !== slugPath) return null;
      reads += 1;
      if (reads === 1) return { status: 503, json: { detail: 'Reintento de QA' } };
      await ready;
      return { status: 200, json: buildPublicDiagnostic() };
    });

    try {
      await page.goto(`/diagnostic/${slug}/`, { waitUntil: 'domcontentloaded' });
      const retry = page.getByRole('button', { name: 'Reintentar' });
      await expect(retry).toBeVisible();
      expect(tracking).toEqual([]);

      const requested = page.waitForRequest(request => request.url().endsWith('/api/' + slugPath));
      await retry.click();
      await requested;
      expect(tracking).toEqual([]);
      release();

      await expect(page.getByTestId('diagnostic-cover')).toBeVisible();
      await expect.poll(() => tracking.map(({ uuid, action }) => [uuid, action])).toEqual([[TEST_UUID, 'track']]);
      const now = new Date();
      await page.clock.setFixedTime(now);
      await enterDiagnostic(page);
      await page.clock.setFixedTime(new Date(now.getTime() + 1500));
      await page.getByRole('button', { name: /siguiente/i }).click();
      await expect.poll(() => tracking.map(({ uuid, action }) => [uuid, action])).toEqual([
        [TEST_UUID, 'track'], [TEST_UUID, 'track-section'],
      ]);
      expect(tracking[1].payload.session_id).toBe(tracking[0].payload.session_id);
    } finally {
      release();
    }
  });

  test('a superseded public link cannot change the next visit or the prior beacon', {
    tag: [...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest', '@outcome:success'],
  }, async ({ page }) => {
    const previous = 'pino-ficticio';
    const delayed = 'temporal-ficticio';
    const nextUuid = 'dd222222-2222-2222-2222-222222222222';
    const delayedUuid = 'dd333333-3333-3333-3333-333333333333';
    const tracking = captureTracking(page);
    let release;
    const ready = new Promise(resolve => { release = resolve; });
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === `diagnostics/public/by-slug/${previous}/`) {
        return { status: 200, json: buildPublicDiagnostic() };
      }
      if (apiPath === `diagnostics/public/by-slug/${delayed}/`) {
        await ready;
        return { status: 200, json: buildPublicDiagnostic({ uuid: delayedUuid, title: 'Diagnóstico temporal' }) };
      }
      if (apiPath === `diagnostics/public/${nextUuid}/`) {
        return { status: 200, json: buildPublicDiagnostic({ uuid: nextUuid, title: 'Diagnóstico siguiente' }) };
      }
      return null;
    });

    try {
      await page.goto(`/diagnostic/${previous}/`, { waitUntil: 'domcontentloaded' });
      await waitForNuxtApp(page);
      await expect.poll(() => tracking.filter(event => event.action === 'track').length).toBe(1);
      const now = new Date();
      await page.clock.setFixedTime(now);
      await enterDiagnostic(page);
      await page.clock.setFixedTime(new Date(now.getTime() + 1500));

      const delayedRequest = page.waitForRequest(request => request.url().endsWith(`/by-slug/${delayed}/`));
      await openWithinApp(page, `/diagnostic/${delayed}/`);
      await delayedRequest;
      await openWithinApp(page, `/diagnostic/${nextUuid}/`);
      await expect(page.getByRole('heading', { name: 'Diagnóstico siguiente' })).toBeVisible();
      release();

      await expect.poll(() => tracking.map(({ uuid, action }) => [uuid, action])).toEqual([
        [TEST_UUID, 'track'], [TEST_UUID, 'track-section'], [nextUuid, 'track'],
      ]);
      expect(tracking[1].payload.session_id).toBe(tracking[0].payload.session_id);
      expect(tracking[2].payload.session_id).not.toBe(tracking[0].payload.session_id);
    } finally {
      release();
    }
  });

  test('leaving the document sends one final section visit for the resolved UUID', {
    tag: [...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest', '@outcome:success'],
  }, async ({ page }) => {
    const slug = 'pino-ficticio';
    const tracking = captureTracking(page);
    await recordSectionBeacons(page);
    await mockPublicApi(page, buildPublicDiagnostic(), { slug });
    await page.route('**/pa380-leave-document', route => route.fulfill({
      contentType: 'text/html', body: '<h1>Destino de prueba</h1>',
    }));

    await page.goto(`/diagnostic/${slug}/`, { waitUntil: 'domcontentloaded' });
    await expect.poll(() => tracking.filter(event => event.action === 'track').length).toBe(1);
    const now = new Date();
    await page.clock.setFixedTime(now);
    await enterDiagnostic(page);
    await page.clock.setFixedTime(new Date(now.getTime() + 1500));
    await page.goto('/pa380-leave-document');

    await expect(page.getByRole('heading', { name: 'Destino de prueba' })).toBeVisible();
    expect(await sectionBeacons(page)).toEqual([{
      url: `/api/diagnostics/public/${TEST_UUID}/track-section/`,
      payload: expect.objectContaining({ session_id: tracking[0].payload.session_id, section_type: 'purpose' }),
    }]);
  });

  test('panel preview omits visit and section tracking', {
    // quality: allow-deep-link (Panel opens this preview URL directly in a new tab)
    tag: [...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest', '@outcome:display'],
  }, async ({ page }) => {
    const tracking = captureTracking(page);
    await recordSectionBeacons(page);
    await mockPublicApi(page, buildPublicDiagnostic());
    await page.route('**/pa380-leave-document', route => route.fulfill({
      contentType: 'text/html', body: '<h1>Destino de prueba</h1>',
    }));
    await page.goto(`/diagnostic/${TEST_UUID}/?preview=1`, { waitUntil: 'domcontentloaded' });
    const now = new Date();
    await page.clock.setFixedTime(now);
    await page.getByTestId('diagnostic-start-journey').click();
    await page.clock.setFixedTime(new Date(now.getTime() + 1500));
    await page.getByRole('button', { name: /siguiente/i }).click();

    await expect(page.getByText('Sección 2 de', { exact: false })).toBeVisible();
    await page.clock.setFixedTime(new Date(now.getTime() + 3000));
    await page.goto('/pa380-leave-document');
    await expect(page.getByRole('heading', { name: 'Destino de prueba' })).toBeVisible();
    expect(tracking).toEqual([]);
    expect(await sectionBeacons(page)).toEqual([]);
  });

  test('clicking next advances the active section', {
    tag: ['@outcome:display', ...DIAGNOSTIC_PUBLIC_VIEW, '@role:guest'],
  }, async ({ page }) => {
    const diagnostic = buildPublicDiagnostic({ phase: 'final' });
    await mockPublicApi(page, diagnostic);

    await page.goto(`/diagnostic/${TEST_UUID}/`, { waitUntil: 'domcontentloaded' });
    await enterDiagnostic(page);
    await expect(page.getByText('Sección 1 de', { exact: false })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /siguiente/i }).click();
    await expect(page.getByText('Sección 2 de', { exact: false })).toBeVisible();
  });
});
