/**
 * E2E tests for the platform client document portal.
 *
 * Covers three P1 client flows on /platform/documents:
 *   @flow:platform-client-document-portal  — list main contract + annexes, download PDF, empty state
 *   @flow:platform-client-email-validation — request 6-digit OTP, confirm, error path, already-verified
 *   @flow:platform-client-document-sign    — click-to-accept sign, unverified-email gate, already-signed
 *
 * API base is /api/accounts/ (usePlatformApi), so store calls map to `accounts/*` paths.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import {
  PLATFORM_CLIENT_DOCUMENT_PORTAL,
  PLATFORM_CLIENT_EMAIL_VALIDATION,
  PLATFORM_CLIENT_DOCUMENT_SIGN,
} from '../helpers/flow-tags.js';
import { setPlatformAuth, mockPlatformClient } from '../helpers/platform-auth.js';

const MAIN_UUID = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
const ANNEX_UUID = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
const AMENDMENT_UUID = 'cccccccc-cccc-cccc-cccc-cccccccccccc';

const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });

const mainDoc = (overrides = {}) => ({
  uuid: MAIN_UUID,
  title: 'Contrato de Servicios',
  requires_signature: true,
  signed: false,
  signed_at: null,
  ...overrides,
});

const annexDoc = () => ({
  uuid: ANNEX_UUID,
  title: 'Anexo Técnico',
  requires_signature: false,
});

/**
 * @param {object} opts
 * @param {boolean} [opts.emailVerified] initial email-verified state from the documents payload
 * @param {boolean} [opts.mainSigned] whether the main document is already signed
 * @param {boolean} [opts.empty] return no documents (empty-state branch)
 * @param {boolean} [opts.amendment] a second document to sign, unsigned, after the main one
 * @param {object}  [opts.confirm] override for the email-confirm response (e.g. { status: 400, detail })
 */
function setupMocks(page, opts = {}) {
  const { emailVerified = true, mainSigned = false, empty = false, amendment = false, confirm } = opts;
  const amendmentDoc = (overrides = {}) => mainDoc({ uuid: AMENDMENT_UUID, title: 'Otrosí 1', ...overrides });
  return mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === 'accounts/me/' && method === 'GET') return json(mockPlatformClient);
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') return json({ unread_count: 0 });
    if (apiPath === 'accounts/projects/' && method === 'GET') return json([]);

    if (apiPath === 'accounts/documents/' && method === 'GET') {
      return json({
        documents: empty ? [] : [
          mainDoc({ signed: mainSigned, signed_at: mainSigned ? '2026-07-04T10:00:00Z' : null }),
          ...(amendment ? [amendmentDoc()] : []),
          annexDoc(),
        ],
        email: mockPlatformClient.email,
        email_verified: emailVerified,
      });
    }
    if (apiPath === `accounts/documents/${MAIN_UUID}/pdf/` && method === 'GET') {
      return { status: 200, contentType: 'application/pdf', body: '%PDF-1.4 fake-e2e-pdf' };
    }
    if (apiPath === 'accounts/email/verify/request/' && method === 'POST') {
      return json({ detail: 'Te enviamos un código a tu correo.' });
    }
    if (apiPath === 'accounts/email/verify/confirm/' && method === 'POST') {
      if (confirm) return { status: confirm.status, contentType: 'application/json', body: JSON.stringify({ detail: confirm.detail }) };
      return json({ detail: 'Correo validado.' });
    }
    if (apiPath === `accounts/documents/${MAIN_UUID}/sign/` && method === 'POST') {
      return json(mainDoc({ signed: true, signed_at: '2026-07-04T10:00:00Z' }));
    }
    if (apiPath === `accounts/documents/${AMENDMENT_UUID}/sign/` && method === 'POST') {
      return json(amendmentDoc({ signed: true, signed_at: '2026-07-05T10:00:00Z' }));
    }
    return null;
  });
}

test.describe('Platform Client Document Portal', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  test('lists the main contract first and its annexes', {
    tag: ['@outcome:display', ...PLATFORM_CLIENT_DOCUMENT_PORTAL, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true });
    // Enter the portal by navigating via the platform nav (not a deep link) —
    // display flows must prove the link actually routes here.
    await page.goto('/platform/projects', { waitUntil: 'domcontentloaded' });
    await page.getByRole('link', { name: 'Documentos' }).click();
    await page.waitForURL(/\/platform\/documents/, { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('heading', { name: 'Mis documentos' })).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole('heading', { name: 'Anexos' })).toBeVisible();

    // The main contract must render before its annexes, not merely both
    // be present — catches a regression that reorders the sections.
    const documentTitles = page.getByText(/^(Contrato de Servicios|Anexo Técnico)$/);
    await expect(documentTitles.nth(0)).toHaveText('Contrato de Servicios');
    await expect(documentTitles.nth(1)).toHaveText('Anexo Técnico');
  });

  test('downloads the main document PDF', {
    tag: [...PLATFORM_CLIENT_DOCUMENT_PORTAL, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Contrato de Servicios' })).toBeVisible({ timeout: 30000 });

    const [pdfResponse] = await Promise.all([
      page.waitForResponse((r) => r.url().includes(`documents/${MAIN_UUID}/pdf/`)),
      page.getByRole('button', { name: 'Descargar PDF' }).click(),
    ]);
    expect(pdfResponse.status()).toBe(200);
  });

  test('shows empty state when the client has no documents', {
    tag: ['@outcome:display', ...PLATFORM_CLIENT_DOCUMENT_PORTAL, '@role:platform-client'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (empty state has no interactable step)
    await setupMocks(page, { emailVerified: true, empty: true });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Todavía no tienes documentos disponibles.')).toBeVisible({ timeout: 30000 });
  });

  test('a list that does not load says so and loads on retry', {
    // Bug this catches: the failed request reads as «you have no documents», and asks to validate an empty email.
    tag: [...PLATFORM_CLIENT_DOCUMENT_PORTAL, '@role:platform-client', '@outcome:failure'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true });
    let answers = false;
    await page.route('**/api/accounts/documents/', (route) => (answers
      ? route.fallback()
      : route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })));
    await page.goto('/platform/projects', { waitUntil: 'domcontentloaded' });
    await page.getByRole('link', { name: 'Documentos' }).click();

    const alert = page.getByRole('alert').filter({ hasText: 'No pudimos cargar tus documentos.' });
    await expect(alert).toBeVisible({ timeout: 30000 });
    await expect(page.getByText('Todavía no tienes documentos disponibles.')).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Valida tu correo electrónico' })).toHaveCount(0);

    answers = true;
    await alert.getByRole('button', { name: 'Reintentar' }).click();
    await expect(page.getByRole('heading', { name: 'Contrato de Servicios' })).toBeVisible();
    await expect(alert).toHaveCount(0);
  });

  test('a download that fails says so next to its document until the next one arrives', {
    // Bug this catches: the PDF never arrives and nothing on the page tells the client.
    tag: [...PLATFORM_CLIENT_DOCUMENT_PORTAL, '@role:platform-client', '@outcome:failure'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true });
    let answers = false;
    await page.route(`**/api/accounts/documents/${MAIN_UUID}/pdf/`, (route) => (answers
      ? route.fallback()
      : route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"Failed to generate PDF."}' })));
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });

    const contract = page.getByRole('region', { name: 'Contrato de Servicios' });
    await contract.getByRole('button', { name: 'Descargar PDF' }).click({ timeout: 30000 });
    await expect(contract.getByRole('alert')).toHaveText('No se pudo descargar el PDF. Intenta de nuevo.');

    answers = true;
    await contract.getByRole('button', { name: 'Descargar PDF' }).click();
    await expect(contract.getByRole('alert')).toHaveCount(0);
  });
});

test.describe('Platform Client Email Validation', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  test('sends a code then confirms and shows the validated banner', {
    tag: [...PLATFORM_CLIENT_EMAIL_VALIDATION, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: false });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('heading', { name: 'Valida tu correo electrónico' })).toBeVisible({ timeout: 30000 });

    await page.getByRole('button', { name: 'Enviar código' }).click();
    await page.getByPlaceholder('Código de 6 dígitos').fill('123456');
    await page.getByRole('button', { name: 'Validar correo' }).click();

    await expect(page.getByText('Tu correo está validado. Ya puedes firmar tus documentos.')).toBeVisible();
  });

  test('shows an error when the code is invalid', {
    tag: ['@outcome:error', ...PLATFORM_CLIENT_EMAIL_VALIDATION, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, {
      emailVerified: false,
      confirm: { status: 400, detail: 'El código ingresado no es válido.' },
    });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('heading', { name: 'Valida tu correo electrónico' })).toBeVisible({ timeout: 30000 });
    await page.getByRole('button', { name: 'Enviar código' }).click();
    await page.getByPlaceholder('Código de 6 dígitos').fill('000000');
    await page.getByRole('button', { name: 'Validar correo' }).click();

    await expect(page.getByText('El código ingresado no es válido.')).toBeVisible();
  });

  test('shows the validated banner and no card when email is already verified', {
    tag: [...PLATFORM_CLIENT_EMAIL_VALIDATION, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });

    await expect(page.getByText('Tu correo está validado. Ya puedes firmar tus documentos.')).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole('heading', { name: 'Valida tu correo electrónico' })).not.toBeVisible();
  });
});

test.describe('Platform Client Document Sign', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  test('signs the main document via the confirmation modal', {
    tag: [...PLATFORM_CLIENT_DOCUMENT_SIGN, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true, mainSigned: false });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Contrato de Servicios' })).toBeVisible({ timeout: 30000 });

    await page.getByRole('button', { name: 'Aceptar y firmar' }).click();
    await expect(page.getByRole('heading', { name: 'Firmar documento' })).toBeVisible();

    await page.getByRole('checkbox').check();
    await Promise.all([
      page.waitForResponse((r) => r.url().includes(`documents/${MAIN_UUID}/sign/`)),
      page.getByRole('button', { name: 'Confirmar firma' }).click(),
    ]);

    await expect(page.getByText(/Firmado el/)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Aceptar y firmar' })).not.toBeVisible();
  });

  test('signs the second document when the first one is already signed', {
    // Bug this catches: only the first document to sign is on the page, so the amendment can never be signed.
    tag: [...PLATFORM_CLIENT_DOCUMENT_SIGN, '@role:platform-client', '@outcome:success'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true, mainSigned: true, amendment: true });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });

    const contract = page.getByRole('region', { name: 'Contrato de Servicios' });
    const amendment = page.getByRole('region', { name: 'Otrosí 1' });
    await expect(contract.getByText(/Firmado el/)).toBeVisible({ timeout: 30000 });
    await expect(contract.getByRole('button', { name: 'Aceptar y firmar' })).toHaveCount(0);

    await amendment.getByRole('button', { name: 'Aceptar y firmar' }).click();
    await expect(page.getByText('Vas a aceptar y firmar Otrosí 1.')).toBeVisible();
    await page.getByRole('checkbox').check();
    await Promise.all([
      page.waitForRequest((r) => r.method() === 'POST' && r.url().includes(`documents/${AMENDMENT_UUID}/sign/`)),
      page.getByRole('button', { name: 'Confirmar firma' }).click(),
    ]);

    await expect(amendment.getByText(/Firmado el/)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Aceptar y firmar' })).toHaveCount(0);
  });

  test('a failed sign shows the error inside the modal and keeps it open', {
    // Bug this catches: a sign failure that still closes the modal or shows
    // the signed state, when the backend never recorded the signature.
    tag: [...PLATFORM_CLIENT_DOCUMENT_SIGN, '@role:platform-client', '@outcome:error'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true, mainSigned: false });

    // Dedicated route for the sign POST (registered after setupMocks() →
    // LIFO priority wins). The shared setupMocks() helper has no override
    // hook for this endpoint (unlike its `confirm` param for email
    // validation), so register directly — same technique proven for the
    // proposal multi-send POST override.
    await page.route(`**/api/accounts/documents/${MAIN_UUID}/sign/`, (route) => {
      if (route.request().method() !== 'POST') { route.continue(); return; }
      route.fulfill({
        status: 400,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'La firma no pudo completarse. Intenta nuevamente.' }),
      });
    });

    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Contrato de Servicios' })).toBeVisible({ timeout: 30000 });

    await page.getByRole('button', { name: 'Aceptar y firmar' }).click();
    const modalHeading = page.getByRole('heading', { name: 'Firmar documento' });
    await expect(modalHeading).toBeVisible();

    await page.getByRole('checkbox').check();
    await page.getByRole('button', { name: 'Confirmar firma' }).click();

    await expect(page.getByText('La firma no pudo completarse. Intenta nuevamente.')).toBeVisible({ timeout: 10000 });
    // The modal STAYS open — the failed sign never got treated as success.
    await expect(modalHeading).toBeVisible();
  });

  test('sign button is disabled until the email is verified', {
    tag: [...PLATFORM_CLIENT_DOCUMENT_SIGN, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: false, mainSigned: false });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Contrato de Servicios' })).toBeVisible({ timeout: 30000 });

    await expect(page.getByRole('button', { name: 'Aceptar y firmar' })).toBeDisabled();
  });

  test('already-signed document shows the signed state and hides the sign button', {
    tag: [...PLATFORM_CLIENT_DOCUMENT_SIGN, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { emailVerified: true, mainSigned: true });
    await page.goto('/platform/documents', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Contrato de Servicios' })).toBeVisible({ timeout: 30000 });

    await expect(page.getByText(/Firmado el/)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Aceptar y firmar' })).not.toBeVisible();
  });
});
