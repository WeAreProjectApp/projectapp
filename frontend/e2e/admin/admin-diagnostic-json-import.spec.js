/**
 * E2E tests for admin Web App Diagnostic — JSON tab (import branch).
 *
 * Covers: paste valid JSON → preview renders; click "Aplicar JSON" issues
 * PATCH /update/ + POST /sections/bulk-update/; invalid JSON, or the JSON of
 * another diagnostic, blocks apply.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_DIAGNOSTIC_JSON_IMPORT } from '../helpers/flow-tags.js';

const DIAG_ID = 21;

const authOk = {
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify({ user: { username: 'admin', is_staff: true } }),
};

function buildDiagnostic(overrides = {}) {
  return {
    id: DIAG_ID,
    uuid: 'diag-json-import-uuid',
    title: 'Diagnóstico original',
    status: 'draft',
    language: 'es',
    client: { id: 1, name: 'AcmeCorp', email: 'acme@example.com' },
    client_name: 'AcmeCorp',
    investment_amount: 1000000,
    currency: 'COP',
    payment_terms: {},
    duration_label: '',
    size_category: '',
    radiography: {},
    view_count: 0,
    last_viewed_at: null,
    sections: [
      { id: 501, section_type: 'purpose', title: 'Propósito', order: 1, is_enabled: true, visibility: 'both', content_json: {} },
      { id: 502, section_type: 'scope', title: 'Alcance', order: 2, is_enabled: true, visibility: 'final', content_json: {} },
    ],
    attachments: [],
    public_url: '/diagnostic/diag-json-import-uuid',
    ...overrides,
  };
}

const importPayload = {
  metadata: {
    title: 'Diagnóstico importado',
    language: 'es',
    investment_amount: 2500000,
    currency: 'USD',
    client: { id: 77, name: 'Globex S.A.', email: 'globex@example.com' },
  },
  sections: [
    { id: 501, section_type: 'purpose', title: 'Propósito (importado)', order: 1, is_enabled: true, visibility: 'both', content_json: { paragraphs: ['Nuevo texto'] } },
    { id: 502, section_type: 'scope', title: 'Alcance', order: 2, is_enabled: true, visibility: 'final', content_json: { considerations: ['Item A'] } },
  ],
};

test.describe('Admin Diagnostic — JSON tab (import)', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: 9100, role: 'admin', is_staff: true },
    });
  });

  // Falla si aplicar un JSON da por guardada la URL que quedó a medio escribir en General.
  test('applying a JSON keeps the custom address as not saved', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const answered = ['detail', 'update', 'sections/bulk-update'].map((path) => `diagnostics/${DIAG_ID}/${path}/`);
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (!answered.includes(apiPath)) return null;
      return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic({ slug: 'acmecorp' })) };
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByTestId('diagnostic-slug-input').fill('otra-url', { timeout: 15000 });
    await page.getByRole('tab', { name: 'JSON' }).click();
    await page.getByPlaceholder(/Pega aquí el JSON completo/i)
      .fill(JSON.stringify({ metadata: { title: 'Diagnóstico importado' }, sections: importPayload.sections }));
    await page.getByRole('button', { name: /Aplicar JSON/i }).click();

    await expect(page.getByText('JSON aplicado correctamente.')).toBeVisible();
    await expect(page.getByTestId('diagnostic-unsaved-notice')).toContainText('URL personalizada sin guardar');
  });

  test('pasting valid JSON renders the preview card and enables Aplicar', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    const textarea = page.getByPlaceholder(/Pega aquí el JSON completo/i);
    await textarea.fill(JSON.stringify(importPayload));

    await expect(page.getByText('Globex S.A.', { exact: true })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/^Secciones: 2$/)).toBeVisible();
    await expect(page.getByRole('button', { name: /Aplicar JSON/i })).toBeEnabled();
  });

  test('invalid JSON shows an error message and hides the Aplicar button', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    const textarea = page.getByPlaceholder(/Pega aquí el JSON completo/i);
    await textarea.fill('{ not valid json');

    await expect(page.getByText(/JSON inválido/)).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole('button', { name: /Aplicar JSON/i })).toHaveCount(0);
  });

  test('the JSON of another diagnostic names its sections and cannot be applied', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    const fromAnother = { ...importPayload, sections: importPayload.sections.map((s) => ({ ...s, id: s.id + 400 })) };
    await page.getByPlaceholder(/Pega aquí el JSON completo/i).fill(JSON.stringify(fromAnother));

    await expect(page.getByText('JSON inválido: estas secciones no son de este diagnóstico: Propósito (importado), Alcance. Usa como base el JSON de esta pestaña.')).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole('button', { name: /Aplicar JSON/i })).toHaveCount(0);
  });

  test('clicking "Aplicar JSON" issues PATCH /update/ and POST /sections/bulk-update/', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let updateBody = null;
    let bulkBody = null;

    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        updateBody = route.request().postDataJSON();
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(buildDiagnostic({
            title: 'Diagnóstico importado',
            investment_amount: 2500000,
            currency: 'USD',
          })),
        };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/bulk-update/` && method === 'POST') {
        bulkBody = route.request().postDataJSON();
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(buildDiagnostic({ sections: importPayload.sections })),
        };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    const textarea = page.getByPlaceholder(/Pega aquí el JSON completo/i);
    await textarea.fill(JSON.stringify(importPayload));

    await page.getByRole('button', { name: /Aplicar JSON/i }).click();

    await expect(page.getByText('JSON aplicado correctamente.')).toBeVisible({ timeout: 10000 });

    expect(updateBody).toMatchObject({
      title: 'Diagnóstico importado',
      currency: 'USD',
      investment_amount: 2500000,
      client_id: 77,
    });
    expect(Array.isArray(bulkBody?.sections)).toBe(true);
    expect(bulkBody.sections).toHaveLength(2);
    expect(bulkBody.sections[0]).toMatchObject({ id: 501, title: 'Propósito (importado)' });
  });

  test('a refused general field is named and the sections are not sent', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    let sectionsSent = false;
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        return {
          status: 400,
          contentType: 'application/json',
          body: JSON.stringify({
            error: 'Datos inválidos.', code: 'validation_error', currency: ['"EUR" is not a valid choice.'],
          }),
        };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/bulk-update/`) sectionsSent = true;
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    await page.getByPlaceholder(/Pega aquí el JSON completo/i).fill(JSON.stringify(importPayload));
    await page.getByRole('button', { name: /Aplicar JSON/i }).click();

    await expect(page.getByText('No se aplicó nada. currency: "EUR" is not a valid choice.')).toBeVisible({ timeout: 10000 });
    expect(sectionsSent).toBe(false);
  });

  test('a cut while saving the general data does not say that nothing was applied', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        return { status: 502, contentType: 'text/html', body: '<html><body>Bad Gateway</body></html>' };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    await page.getByPlaceholder(/Pega aquí el JSON completo/i).fill(JSON.stringify(importPayload));
    await page.getByRole('button', { name: /Aplicar JSON/i }).click();

    await expect(page.getByText('No sabemos si los datos generales se guardaron. Las secciones no se enviaron. Actualiza la página para ver cómo quedó.')).toBeVisible({ timeout: 10000 });
  });

  test('server error on bulk-update surfaces as inline error message', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/sections/bulk-update/` && method === 'POST') {
        return { status: 400, contentType: 'application/json', body: JSON.stringify({ error: 'sections payload malformed' }) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByRole('tab', { name: 'JSON' }).click();

    await page.getByPlaceholder(/Pega aquí el JSON completo/i).fill(JSON.stringify(importPayload));
    await page.getByRole('button', { name: /Aplicar JSON/i }).click();

    await expect(page.getByText(/fallaron las secciones/i)).toBeVisible({ timeout: 10000 });
  });

  test('legacy ?tab= URLs resolve to the new tab ids', {
    tag: [...ADMIN_DIAGNOSTIC_JSON_IMPORT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    // The redirect is state-level (activeTab), not a URL rewrite: a bookmarked legacy
    // tab id lands the user on the new tab (aria-selected on the resolved tab button).
    const redirects = [
      { legacy: 'plantillas', tabName: 'JSON' },
      { legacy: 'pricing', tabName: 'General' },
      { legacy: 'radiography', tabName: 'Secciones' },
    ];
    for (const { legacy, tabName } of redirects) {
      await page.goto(`/panel/diagnostics/${DIAG_ID}/edit?tab=${legacy}`, { waitUntil: 'domcontentloaded' });
      await expect(page.getByRole('tab', { name: tabName })).toHaveAttribute('aria-selected', 'true', { timeout: 15000 });
    }

    // Content-level confirmation for plantillas → json: the import textarea is shown.
    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit?tab=plantillas`, { waitUntil: 'domcontentloaded' });
    await expect(page.getByPlaceholder(/Pega aquí el JSON completo/i)).toBeVisible({ timeout: 15000 });
  });
});
