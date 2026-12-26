/**
 * E2E tests for admin Web App Diagnostics — edit page render (admin-diagnostic-edit)
 * and delete flow from the list page (admin-diagnostic-delete).
 *
 * Covers: edit page renders 10 tabs and Resumen read-only data; list page 3-dot
 * menu opens, Eliminar triggers ConfirmModal, and DELETE API is called on confirm.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import {
  ADMIN_DIAGNOSTIC_EDIT,
  ADMIN_DIAGNOSTIC_DELETE,
} from '../helpers/flow-tags.js';

const DIAG_ID = 55;

const authOk = {
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify({ user: { username: 'admin', is_staff: true } }),
};

function buildDiagnostic(overrides = {}) {
  return {
    id: DIAG_ID,
    uuid: 'diag-edit-delete-uuid-5555',
    title: 'Diagnóstico — AcmeCorp',
    status: 'negotiating',
    language: 'es',
    client: { name: 'AcmeCorp', email: 'acme@example.com' },
    client_name: 'AcmeCorp',
    investment_amount: null,
    currency: 'COP',
    payment_terms: {},
    duration_label: '',
    size_category: '',
    radiography: {},
    view_count: 3,
    last_viewed_at: null,
    documents: [],
    attachments: [],
    public_url: `/diagnostic/diag-edit-delete-uuid-5555`,
    ...overrides,
  };
}

// ── Edit page ─────────────────────────────────────────────────────────────────

test.describe('Admin Diagnostic — Edit page', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: 9200, role: 'admin', is_staff: true },
    });
  });

  // Falla si, al guardar con otro cliente, la pantalla sigue mostrando un dato que no quedó guardado.
  test('shows the contact data that were saved with another client', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const beto = {
      id: 702, name: 'Beto Ruiz', email: 'beto@example.com',
      phone: '', company: 'Ruiz SAS', is_email_placeholder: false,
    };
    const diagnostic = buildDiagnostic({
      client: { ...beto, id: 701, name: 'AcmeCorp', email: 'acme@example.com' },
      client_phone: '+57 300 000 0001',
    });
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(diagnostic);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([beto]);
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        // El servidor toma el teléfono repetido por el del cliente anterior y pone el de la ficha nueva.
        return json({
          ...diagnostic, client: beto, client_name: beto.name, client_email: beto.email, client_phone: '',
          client_company: beto.company,
        });
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const phone = page.getByTestId('diagnostic-edit-client-phone');
    await expect(phone).toHaveValue('+57 300 000 0001');
    await page.getByTestId('diagnostic-edit-client-autocomplete').fill('beto');
    await page.getByTestId('client-autocomplete-option-702').click();
    await phone.fill('+57 300 000 0001');
    await page.getByTestId('diagnostic-edit-submit').click();

    await expect(page.getByRole('alert').filter({ hasText: 'Diagnóstico actualizado.' })).toBeVisible();
    await expect(phone).toHaveValue('');
    await expect(page.getByTestId('diagnostic-edit-client-name')).toHaveValue('Beto Ruiz');
    await expect(page.getByTestId('diagnostic-edit-client-company')).toHaveValue('Ruiz SAS');
    await expect(page.getByTestId('diagnostic-unsaved-notice')).toHaveCount(0);
  });

  // Falla si guardar los datos generales da por guardado lo que no se mandó: la URL, que tiene su botón, o lo escrito mientras contestaba.
  test('saving the general data keeps as not saved what it did not send', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const diagnostic = buildDiagnostic({ slug: 'acmecorp' });
    let answerSave;
    const held = new Promise((resolve) => { answerSave = resolve; });
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(diagnostic);
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        await held;
        return json({ ...diagnostic, title: route.request().postDataJSON().title });
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const title = page.getByTestId('diagnostic-edit-title');
    await page.getByTestId('diagnostic-slug-input').fill('otra-url', { timeout: 15000 });
    await title.fill('Título enviado');
    await page.getByTestId('diagnostic-edit-submit').click();
    await title.fill('Título escrito después');
    answerSave();

    await expect(page.getByRole('alert').filter({ hasText: 'Diagnóstico actualizado.' })).toBeVisible();
    await expect(page.getByTestId('diagnostic-unsaved-notice')).toContainText('Título y URL personalizada sin guardar');
    await expect(title).toHaveValue('Título escrito después');
  });

  // Falla si lo devuelto a su valor de antes mientras el guardado contesta figura como guardado: en el servidor quedó el otro.
  test('a value put back while the save answers is still not saved', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const diagnostic = buildDiagnostic({ expires_at: '2027-01-15T15:00:00Z' });
    const saves = [];
    let answerSave;
    const held = new Promise((resolve) => { answerSave = resolve; });
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(diagnostic);
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        saves.push(route.request().postDataJSON());
        await held;
        return json({ ...diagnostic, ...saves.at(-1) });
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const title = page.getByTestId('diagnostic-edit-title');
    const expiry = page.getByLabel('Vigencia de la propuesta');
    const notice = page.getByTestId('diagnostic-unsaved-notice');
    await expect(expiry).toHaveValue(/^2027-01-15T/, { timeout: 15000 });
    const expiryBefore = await expiry.inputValue();
    await title.fill('Título enviado');
    await expiry.fill('2027-02-20T10:00');
    await page.getByTestId('diagnostic-edit-submit').click();
    await title.fill(diagnostic.title);
    await expiry.fill(expiryBefore);
    answerSave();

    await expect(notice).toContainText('Título y fecha de expiración sin guardar');
    await page.getByTestId('diagnostic-edit-submit').click();
    await expect(notice).toHaveCount(0);
    expect(saves[1]).toMatchObject({ title: diagnostic.title, expires_at: new Date(expiryBefore).toISOString() });
  });

  test('edit page renders all navigation tabs', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);

    await expect(page.getByRole('tab', { name: 'General', exact: true })).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('tab', { name: 'Secciones' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Prompt diagnóstico' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'JSON' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Actividad' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Analytics' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Correos' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Documentos' })).toBeVisible();
  });

  // Falla si, mientras carga un diagnóstico o cuando no se puede leer, la página muestra el que se había abierto antes.
  test('a diagnostic that cannot be read never shows the one opened before', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    const other = buildDiagnostic({ id: 56, uuid: 'diag-edit-delete-uuid-5656', title: 'Diagnóstico — Brisa' });
    const json = (body, status = 200) => ({ status, contentType: 'application/json', body: JSON.stringify(body) });
    let answerOther;
    const held = new Promise((resolve) => { answerOther = resolve; });
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === 'diagnostics/') return json([buildDiagnostic(), other]);
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(buildDiagnostic());
      if (apiPath === `diagnostics/${other.id}/detail/`) {
        await held;
        return json({ error: 'El servidor no pudo leer el diagnóstico.' }, 500);
      }
      return null;
    });

    await page.goto('/panel/diagnostics');
    await page.getByTestId(`diagnostic-open-${DIAG_ID}`).click();
    await expect(page.getByRole('heading', { name: 'Diagnóstico — AcmeCorp' })).toBeVisible({ timeout: 15000 });
    await page.getByRole('link', { name: 'Volver a diagnósticos' }).click();
    await page.getByTestId(`diagnostic-open-${other.id}`).click();

    await expect(page.getByText('Cargando…', { exact: true })).toBeVisible();
    answerOther();
    await expect(page.getByText('El servidor no pudo leer el diagnóstico.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Volver a diagnósticos' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Diagnóstico — AcmeCorp' })).toHaveCount(0);
  });

  // Falla si General se queda con los datos de la visita anterior: guardar los manda todos, y pisa lo que otra persona cambió.
  test('the General tab opens again with what is stored now', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let stored = buildDiagnostic();
    await mockApi(page, async ({ apiPath }) => {
      const body = { 'diagnostics/': [stored], [`diagnostics/${DIAG_ID}/detail/`]: stored }[apiPath];
      if (apiPath === 'auth/check/') return authOk;
      return body ? { status: 200, contentType: 'application/json', body: JSON.stringify(body) } : null;
    });

    await page.goto('/panel/diagnostics');
    await page.getByTestId(`diagnostic-open-${DIAG_ID}`).click();
    const title = page.getByTestId('diagnostic-edit-title');
    await expect(title).toHaveValue('Diagnóstico — AcmeCorp', { timeout: 15000 });
    await page.getByRole('link', { name: 'Volver a diagnósticos' }).click();
    stored = buildDiagnostic({ title: 'Cambiado por otra persona' });
    await page.getByTestId(`diagnostic-open-${DIAG_ID}`).click();

    await expect(title).toHaveValue('Cambiado por otra persona');
  });

  // Falla si «Actualizar» de la pestaña JSON reemplaza lo escrito en General sin preguntar, o si la URL descartada queda como guardada.
  test('refreshing the JSON asks before it replaces what was not saved', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic({ slug: 'acmecorp' })) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const title = page.getByTestId('diagnostic-edit-title');
    const slug = page.getByTestId('diagnostic-slug-input');
    await title.fill('Título sin guardar', { timeout: 15000 });
    await slug.fill('otra-url');
    await page.getByRole('tab', { name: 'JSON' }).click();
    await page.getByTestId('diagnostic-json-refresh').click();
    await page.getByRole('button', { name: 'Descartar y actualizar' }).click();
    await page.getByRole('tab', { name: 'General', exact: true }).click();

    await expect(title).toHaveValue('Diagnóstico — AcmeCorp');
    await expect(slug).toHaveValue('acmecorp');
    await expect(page.getByTestId('diagnostic-unsaved-notice')).toHaveCount(0);
  });

  test('General tab shows client name and language', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);

    await page.getByRole('tab', { name: 'General', exact: true }).click();

    await expect(page.getByText('AcmeCorp').first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole('combobox', { name: 'Idioma', exact: true })).toHaveText('Español');
  });

  // Falla si «Regenerar» escribe el nombre solo, o vuelve a ofrecer las letras del enlace que reemplaza.
  test('regenerating the link of a draft offers the client name with other letters', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const draft = buildDiagnostic({ slug: 'acmecorp-kdtrmwbz', status: 'draft', view_count: 0 });
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(draft) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const slug = page.getByTestId('diagnostic-slug-input');
    await expect(slug).toHaveValue('acmecorp-kdtrmwbz', { timeout: 15000 });
    await page.getByRole('button', { name: 'Regenerar', exact: true }).click();

    await expect(slug).not.toHaveValue('acmecorp-kdtrmwbz');
    await expect(slug).toHaveValue(/^acmecorp-[bcdfghjkmnpqrstvwxz]{8}$/);
  });

  // Falla si «Regenerar» cambia sin avisar el enlace que el cliente ya tiene, o si lo cambia después de «Cancelar».
  test('regenerating a link the client has asks first', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const shared = buildDiagnostic({ slug: 'acmecorp-kdtrmwbz' });
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(shared) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const slug = page.getByTestId('diagnostic-slug-input');
    const regenerate = page.getByRole('button', { name: 'Regenerar', exact: true });
    const warning = page.getByText('Este diagnóstico ya se envió. Si cambias la dirección, el enlace que tiene el cliente deja de abrir.');
    await expect(slug).toHaveValue('acmecorp-kdtrmwbz', { timeout: 15000 });

    await regenerate.click();
    await expect(warning).toBeVisible();
    await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
    await expect(warning).toHaveCount(0);
    await expect(slug).toHaveValue('acmecorp-kdtrmwbz');

    await regenerate.click();
    await page.getByTestId('confirm-modal-confirm').click();
    await expect(slug).not.toHaveValue('acmecorp-kdtrmwbz');
    await expect(slug).toHaveValue(/^acmecorp-[bcdfghjkmnpqrstvwxz]{8}$/);
  });

  // Falla si un diagnóstico que ya se abrió cambia de cliente y nadie avisa que su enlace nombra al anterior.
  test('says that a link somebody has still names the previous client', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const beto = {
      id: 702, name: 'Beto Ruiz', email: 'beto@example.com', phone: '', company: '', is_email_placeholder: false,
    };
    const opened = buildDiagnostic({
      client: { ...beto, id: 701, name: 'AcmeCorp', email: 'acme@example.com' }, slug: 'acmecorp',
    });
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(opened);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([beto]);
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        return json({ ...opened, client: beto, client_name: beto.name, client_email: beto.email });
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await page.getByTestId('diagnostic-edit-client-autocomplete').fill('beto');
    await page.getByTestId('client-autocomplete-option-702').click();
    await page.getByTestId('diagnostic-edit-submit').click();

    await expect(page.getByText('El enlace sigue a nombre de «AcmeCorp».')).toBeVisible();
  });

  test('PATCH to update/ is called when General form is saved', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let patchCalled = false;

    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        patchCalled = true;
        return { status: 200, contentType: 'application/json', body: JSON.stringify(buildDiagnostic()) };
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);

    // Pricing fields now live in the General tab; click "Guardar Cambios" there.
    await page.getByTestId('diagnostic-edit-submit').click();

    await expect(() => expect(patchCalled).toBe(true)).toPass({ timeout: 5000 });
  });

  // Falla si el teléfono y la empresa del cliente anterior siguen en el diagnóstico del que se acaba de elegir.
  test('picking another client leaves blank the contact data it lacks', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const diagnostic = buildDiagnostic({ client_phone: '+57 300 000 0001', client_company: 'Acme SAS' });
    let saved = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(diagnostic);
      if (apiPath.startsWith('proposals/client-profiles/search/')) {
        return json([{
          id: 702, name: 'Beto Ruiz', email: 'beto@example.com', phone: '', company: '', is_email_placeholder: false,
        }]);
      }
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        saved = route.request().postDataJSON();
        return json(diagnostic);
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    await expect(page.getByTestId('diagnostic-edit-client-phone')).toHaveValue('+57 300 000 0001');
    await page.getByTestId('diagnostic-edit-client-autocomplete').fill('beto');
    await page.getByTestId('client-autocomplete-option-702').click();

    await expect(page.getByTestId('diagnostic-edit-client-name')).toHaveValue('Beto Ruiz');
    await expect(page.getByTestId('diagnostic-edit-client-phone')).toHaveValue('');
    await expect(page.getByTestId('diagnostic-edit-client-company')).toHaveValue('');

    await page.getByTestId('diagnostic-edit-submit').click();
    await expect.poll(() => saved).toMatchObject({ client_id: 702, client_phone: '', client_company: '' });
  });

  // Falla si, al quitar al cliente, lo que se escribe se guarda a su nombre; o si volver a él trae datos distintos de los guardados.
  test('asks for a client before saving and restores what was saved for the linked one', {
    tag: [...ADMIN_DIAGNOSTIC_EDIT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const client = {
      id: 701, name: 'AcmeCorp', email: 'acme@example.com', phone: '', company: '', is_email_placeholder: false,
    };
    const diagnostic = buildDiagnostic({ client, client_email: 'solo-este-diagnostico@example.com' });
    let saves = 0;
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === `diagnostics/${DIAG_ID}/detail/`) return json(diagnostic);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([client]);
      if (apiPath === `diagnostics/${DIAG_ID}/update/` && method === 'PATCH') {
        saves += 1;
        return json(diagnostic);
      }
      return null;
    });

    await page.goto(`/panel/diagnostics/${DIAG_ID}/edit`);
    const picker = page.getByTestId('diagnostic-edit-client-autocomplete');
    const email = page.getByTestId('diagnostic-edit-client-email');
    await expect(email).toHaveValue('solo-este-diagnostico@example.com');

    await page.getByRole('button', { name: /^(Limpiar selección de cliente|Clear client selection)$/ }).click();
    await picker.press('Escape');
    await expect(picker).toHaveValue('');
    await expect(email).toHaveValue('');

    await email.fill('otra-persona@example.com');
    await page.getByTestId('diagnostic-edit-submit').click();
    await expect(page.getByRole('alert').filter({ hasText: 'Elige un cliente antes de guardar.' })).toBeVisible();
    expect(saves).toBe(0);

    await picker.fill('acme');
    await page.getByTestId('client-autocomplete-option-701').click();
    await expect(email).toHaveValue('solo-este-diagnostico@example.com');
  });
});

// ── Delete flow ───────────────────────────────────────────────────────────────

test.describe('Admin Diagnostic — Delete flow', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: 9200, role: 'admin', is_staff: true },
    });
  });

  test('3-dot button opens actions modal with Eliminar option', {
    tag: [...ADMIN_DIAGNOSTIC_DELETE, '@role:admin'],
  }, async ({ page }) => {
    const diagnostic = buildDiagnostic();

    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === 'diagnostics/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([diagnostic]) };
      }
      return null;
    });

    await page.goto('/panel/diagnostics');
    await expect(page.locator(`[data-testid="diagnostic-row-${DIAG_ID}"]`)).toBeVisible({ timeout: 15000 });

    await page.getByTestId(`diagnostic-actions-${DIAG_ID}`).click();

    await expect(page.getByRole('dialog').getByRole('button', { name: 'Eliminar', exact: true })).toBeVisible({ timeout: 5000 });
  });

  test('confirming delete calls DELETE and removes diagnostic from list', {
    tag: [...ADMIN_DIAGNOSTIC_DELETE, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const diagnostic = buildDiagnostic();
    let deleteCalled = false;
    let diagnostics = [diagnostic];

    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return authOk;
      if (apiPath === 'diagnostics/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(diagnostics) };
      }
      if (apiPath === `diagnostics/${DIAG_ID}/delete/` && method === 'DELETE') {
        deleteCalled = true;
        diagnostics = [];
        return { status: 204, body: '' };
      }
      return null;
    });

    await page.goto('/panel/diagnostics');
    await expect(page.locator(`[data-testid="diagnostic-row-${DIAG_ID}"]`)).toBeVisible({ timeout: 15000 });

    // Open actions modal
    await page.getByTestId(`diagnostic-actions-${DIAG_ID}`).click();

    // Click Eliminar
    await page.getByRole('dialog').getByRole('button', { name: 'Eliminar', exact: true }).click();

    // ConfirmModal: click the danger confirm button
    await page.getByTestId('confirm-modal-confirm').click();

    await expect(() => expect(deleteCalled).toBe(true)).toPass({ timeout: 5000 });
    await expect(page.locator(`[data-testid="diagnostic-row-${DIAG_ID}"]`)).not.toBeVisible({ timeout: 5000 });
  });
});
