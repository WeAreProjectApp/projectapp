/**
 * E2E tests for the JSON-section diagnostic flow (Apr 16, 2026 rewrite).
 *
 * Covers:
 * - Admin opens the Sections tab and sees the 8 seeded section rows.
 * - Admin edits a section's title and the debounced PATCH hits the section endpoint.
 * - Admin keeps typing while a save is on its way, or leaves right after typing.
 * - Admin comes back to the sections and sees what changed on the server.
 * - Admin visits the Actividad tab and can log a note.
 * - Admin visits the Analítica tab and sees the analytics KPI cards.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import {
  ADMIN_DIAGNOSTIC_SECTIONS,
  ADMIN_DIAGNOSTIC_ACTIVITY,
  ADMIN_DIAGNOSTIC_ANALYTICS,
} from '../helpers/flow-tags.js';

const DIAG_ID = 99;
const DIAG_UUID = 'diag-sections-uuid-9999';

const authOk = {
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify({ user: { username: 'admin', is_staff: true } }),
};

function buildSection(overrides = {}) {
  return {
    id: 100,
    section_type: 'purpose',
    title: 'Propósito',
    order: 1,
    is_enabled: true,
    visibility: 'both',
    content_json: {
      index: '1',
      title: 'Propósito',
      paragraphs: ['Intro'],
      scopeNote: '',
      severityTitle: 'Escala de Severidad',
      severityLevels: [],
    },
    ...overrides,
  };
}

function buildDiagnostic(overrides = {}) {
  return {
    id: DIAG_ID,
    uuid: DIAG_UUID,
    title: 'Diagnóstico — Acme',
    status: 'draft',
    language: 'es',
    client: { name: 'Acme', email: 'acme@example.com' },
    client_name: 'Acme',
    investment_amount: null,
    currency: 'COP',
    payment_terms: {},
    duration_label: '',
    size_category: '',
    radiography: {},
    view_count: 0,
    last_viewed_at: null,
    initial_sent_at: null,
    final_sent_at: null,
    responded_at: null,
    sections: [
      buildSection({ id: 100, section_type: 'purpose',           title: 'Propósito',            order: 1, visibility: 'both' }),
      buildSection({ id: 101, section_type: 'radiography',       title: 'Radiografía',          order: 2, visibility: 'both' }),
      buildSection({ id: 102, section_type: 'categories',        title: 'Categorías Evaluadas', order: 3, visibility: 'both' }),
      buildSection({ id: 103, section_type: 'delivery_structure', title: 'Estructura de la Entrega', order: 4, visibility: 'initial' }),
      buildSection({ id: 104, section_type: 'executive_summary', title: 'Resumen Ejecutivo',    order: 5, visibility: 'final' }),
      buildSection({ id: 105, section_type: 'cost',              title: 'Costo y Formas de Pago', order: 6, visibility: 'both' }),
      buildSection({ id: 106, section_type: 'timeline',          title: 'Cronograma',           order: 7, visibility: 'both' }),
      buildSection({ id: 107, section_type: 'scope',             title: 'Alcance y Consideraciones', order: 8, visibility: 'both' }),
    ],
    change_logs: [],
    attachments: [],
    render_context: { client_name: 'Acme', investment_amount: '', currency: 'COP' },
    public_url: `/diagnostic/${DIAG_UUID}/`,
    ...overrides,
  };
}

test.describe('Admin Diagnostic — JSON sections flow', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: 8100, role: 'admin', is_staff: true },
    });
  });

  test('Sections tab lists all 8 seeded sections', {
    tag: [...ADMIN_DIAGNOSTIC_SECTIONS, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Secciones' }).click();

    // quality: disable fragile_locator (section titles have no testids; first match targets the section list item heading)
    await expect(page.getByText('Propósito', { exact: true }).first()).toBeVisible({ timeout: 15000 });
    // quality: disable fragile_locator (section titles have no testids; first match targets the section list item heading)
    await expect(page.getByText('Categorías Evaluadas').first()).toBeVisible();
    // quality: disable fragile_locator (section titles have no testids; first match targets the section list item heading)
    await expect(page.getByText('Alcance y Consideraciones').first()).toBeVisible();
  });

  test('editing a section title autosaves and shows the Guardado confirmation', {
    // Bug this catches: the debounced autosave silently failing to fire, or
    // the "Guardado" confirmation never rendering, leaving the admin unsure
    // whether an edit persisted.
    tag: [...ADMIN_DIAGNOSTIC_SECTIONS, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let patchedBody = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/100/update/` && method === 'PATCH') {
        patchedBody = route.request().postDataJSON();
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...patchedBody }) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Secciones' }).click();

    // The accordion is collapsed by default — expand the Propósito section first.
    await page.getByRole('button', { name: /Propósito/ }).first().click();

    const sectionBody = page.locator('#diagnostic-section-body-100');
    const titleInput = sectionBody.locator('input').first();
    await expect(titleInput).toBeVisible({ timeout: 15000 });
    await titleInput.fill('Propósito revisado');
    await titleInput.blur();

    await expect(() => expect(patchedBody?.title).toBe('Propósito revisado')).toPass({ timeout: 5000 });
    await expect(sectionBody.getByText(/^Guardado /)).toBeVisible({ timeout: 5000 });
  });

  test('a failed section save surfaces the error with a Reintentar affordance', {
    // Bug this catches: an autosave failure that fails silently (no error
    // surfaced) or shows the error but leaves no way to retry, so an edit is
    // lost with no admin awareness.
    tag: [...ADMIN_DIAGNOSTIC_SECTIONS, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/100/update/` && method === 'PATCH') {
        return {
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ error: 'El título excede el límite de caracteres.' }),
        };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Secciones' }).click();

    await page.getByRole('button', { name: /Propósito/ }).first().click();

    const sectionBody = page.locator('#diagnostic-section-body-100');
    const titleInput = sectionBody.locator('input').first();
    await expect(titleInput).toBeVisible({ timeout: 15000 });
    await titleInput.fill('Propósito roto');
    await titleInput.blur();

    const errorAlert = sectionBody.getByRole('alert');
    await expect(errorAlert).toHaveText('⚠ No se guardó: El título excede el límite de caracteres.', { timeout: 10000 });
    await expect(sectionBody.getByRole('button', { name: 'Reintentar' })).toBeVisible();
    // The success confirmation must NOT appear alongside a failed save.
    await expect(sectionBody.getByText(/^Guardado /)).toHaveCount(0);
  });

  test('what is typed while a section is being saved stays on screen and is saved too', {
    // Bug this catches: the answer to a save taking back what was typed after
    // it was sent, while the section says "Guardado".
    tag: [...ADMIN_DIAGNOSTIC_SECTIONS, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const saved = [];
    let answerFirstSave;
    const firstSave = new Promise((resolve) => { answerFirstSave = resolve; });
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/100/update/` && method === 'PATCH') {
        const body = route.request().postDataJSON();
        saved.push(body.content_json);
        if (saved.length === 1) await firstSave;
        return { status: 200, contentType: 'application/json', body: JSON.stringify(body) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Secciones' }).click();
    await page.getByRole('button', { name: /Propósito/ }).first().click();

    const sectionBody = page.locator('#diagnostic-section-body-100');
    // quality: disable fragile_locator (the fields of a section form have no accessible name; its title comes after the section title and the index)
    const formTitle = sectionBody.locator('input[type="text"]').nth(2);
    await expect(formTitle).toBeVisible({ timeout: 15000 });
    await formTitle.fill('Por qué');
    await expect.poll(() => saved.length).toBe(1);
    await formTitle.pressSequentially(' lo hacemos');
    answerFirstSave();

    await expect.poll(() => saved.at(-1).title).toBe('Por qué lo hacemos');
    await expect(formTitle).toHaveValue('Por qué lo hacemos');
    await expect(sectionBody.getByText(/^Guardado /)).toBeVisible({ timeout: 5000 });
  });

  test('leaving right after typing still saves the section', {
    // Bug this catches: the last edit being dropped in silence because the page
    // closed before its save was sent.
    tag: [...ADMIN_DIAGNOSTIC_SECTIONS, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const saved = [];
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/100/update/` && method === 'PATCH') {
        const body = route.request().postDataJSON();
        saved.push(body.content_json);
        return { status: 200, contentType: 'application/json', body: JSON.stringify(body) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Secciones' }).click();
    await page.getByRole('button', { name: /Propósito/ }).first().click();

    // quality: disable fragile_locator (the fields of a section form have no accessible name; its title comes after the section title and the index)
    const formTitle = page.locator('#diagnostic-section-body-100 input[type="text"]').nth(2);
    await expect(formTitle).toBeVisible({ timeout: 15000 });
    await formTitle.fill('Último cambio');
    await page.getByRole('link', { name: 'Volver a diagnósticos' }).click();

    await expect(page).toHaveURL(/\/panel\/diagnostics\/?(\?|$)/);
    await expect.poll(() => saved.at(-1)?.title).toBe('Último cambio');
  });

  test('coming back to the sections shows what changed on the server meanwhile', {
    // Bug this catches: the form keeping the content of the last visit, so the
    // next edit overwrote somebody else's change without a word.
    tag: [...ADMIN_DIAGNOSTIC_SECTIONS, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    let storedTitle = 'Propósito';
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        const diagnostic = buildDiagnostic();
        diagnostic.sections[0].content_json.title = storedTitle;
        return { status: 200, contentType: 'application/json', body: JSON.stringify(diagnostic) };
      }
      return null;
    });

    // quality: allow-deep-link (this test isolates the return to the page; its first entry is only the setup)
    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Secciones' }).click();
    await page.getByRole('button', { name: /Propósito/ }).first().click();
    // quality: disable fragile_locator (the fields of a section form have no accessible name; its title comes after the section title and the index)
    const formTitle = page.locator('#diagnostic-section-body-100 input[type="text"]').nth(2);
    await expect(formTitle).toHaveValue('Propósito', { timeout: 15000 });

    await page.getByRole('link', { name: 'Volver a diagnósticos' }).click();
    await expect(page).toHaveURL(/\/panel\/diagnostics\/?(\?|$)/);
    storedTitle = 'Cambiado por otra persona';
    await page.goBack();
    await page.getByRole('button', { name: /Propósito/ }).first().click();

    await expect(formTitle).toHaveValue('Cambiado por otra persona');
  });

  test('Actividad tab logs a note via POST /activity/create/', {
    tag: [...ADMIN_DIAGNOSTIC_ACTIVITY, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let logged = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/activity/create/` && method === 'POST') {
        logged = JSON.parse(route.request().postData() || '{}');
        return {
          status: 201,
          contentType: 'application/json',
          body: JSON.stringify({
            id: 1, change_type: logged.change_type, description: logged.description,
            field_name: '', old_value: '', new_value: '',
            actor_type: 'seller', created_at: new Date().toISOString(),
          }),
        };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Actividad' }).click();

    const input = page.getByPlaceholder(/descripción de la actividad/i);
    await expect(input).toBeVisible({ timeout: 15000 });
    await input.fill('Primer seguimiento');
    await page.getByRole('button', { name: /registrar/i }).click();

    await expect(() => expect(logged?.description).toBe('Primer seguimiento')).toPass({ timeout: 5000 });
    // The panel-wide notification host renders confirmations in a role="alert" toast.
    await expect(page.getByRole('alert')).toContainText('Actividad registrada.', { timeout: 5000 });
    await expect(input).toHaveValue('');
  });

  test('a note that the server does not store keeps what was written', {
    tag: [...ADMIN_DIAGNOSTIC_ACTIVITY, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    // Bug caught: the description was erased although the note was never stored.
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/activity/create/` && method === 'POST') {
        return { status: 500, contentType: 'application/json', body: '{}' };
      }
      return null;
    });
    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Actividad' }).click();
    const input = page.getByPlaceholder(/descripción de la actividad/i);
    await expect(input).toBeVisible({ timeout: 15000 });
    await input.fill('Llamada con el cliente');

    await page.getByRole('button', { name: /registrar/i }).click();

    await expect(page.getByRole('alert')).toContainText('No se pudo registrar la actividad.');
    await expect(input).toHaveValue('Llamada con el cliente');
  });

  test('Analytics tab shows view-count KPI card', {
    tag: [...ADMIN_DIAGNOSTIC_ANALYTICS, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic({ view_count: 7 })) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/analytics/`) {
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            total_views: 7,
            unique_sessions: 4,
            first_viewed_at: '2026-04-16T12:00:00Z',
            last_viewed_at: '2026-04-16T12:00:00Z',
            time_to_first_view_hours: null,
            time_to_response_hours: null,
            responded_at: null,
            sections: [
              { section_type: 'purpose', section_title: 'Propósito', visit_count: 4, total_time_seconds: 40, avg_time_seconds: 10 },
            ],
            skipped_sections: [],
            device_breakdown: { desktop: 0, mobile: 0, tablet: 0 },
            sessions: [],
            timeline: [],
            funnel: [],
            comparison: { avg_time_to_first_view_hours: null, avg_time_to_response_hours: null, avg_views: null },
            engagement_score: 0,
          }),
        };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'Analytics' }).click();

    // quality: disable fragile_locator (DiagnosticAnalytics has no testids; first match targets the KPI label)
    await expect(page.getByText('Vistas').first()).toBeVisible({ timeout: 15000 });
    // quality: disable fragile_locator (DiagnosticAnalytics has no testids; first match targets the view-count KPI value)
    await expect(page.getByText('7', { exact: true }).first()).toBeVisible();
    // quality: disable fragile_locator (DiagnosticAnalytics has no testids; first match targets the section name in the sections table)
    await expect(page.getByText(/Propósito/).first()).toBeVisible();
  });
});

