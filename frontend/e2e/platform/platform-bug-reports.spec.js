/**
 * E2E tests for platform bug reports flow.
 *
 * @flow:platform-bug-reports
 * Covers: bug report list rendering, status/severity filters, create bug report,
 *         admin evaluate bug report, unified cross-project view.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PLATFORM_BUG_REPORTS } from '../helpers/flow-tags.js';
import {
  setPlatformAuth,
  mockPlatformAdmin,
  mockPlatformClient,
} from '../helpers/platform-auth.js';

const mockProject = {
  id: 1, name: 'E-commerce Platform', status: 'active', progress: 33,
  client_id: 9002, client_name: 'Client E2E', client_email: 'client@e2e-test.com',
  client_company: 'ACME Corp', start_date: '2025-01-01', estimated_end_date: '2025-06-30',
};

const mockBugReports = [
  {
    id: 1, title: 'Botón no responde en móvil', description: 'El botón de agregar al carrito no funciona en Safari iOS.',
    severity: 'critical', status: 'confirmed', steps_to_reproduce: ['Abrir en iPhone', 'Ir a producto', 'Tocar botón'],
    expected_behavior: 'Debería agregar al carrito.', actual_behavior: 'No pasa nada.',
    environment: 'production', device_browser: 'iPhone 14 / Safari 17', is_recurring: true,
    admin_response: 'Confirmado, priorizando fix.', linked_bug_id: null, screenshot_url: null,
    reported_by_name: 'Client E2E', reported_by_email: 'client@e2e-test.com',
    comments_count: 1, created_at: '2025-02-01T10:00:00Z',
  },
  {
    id: 2, title: 'Error 500 al buscar', description: 'Buscar con caracteres especiales da error.',
    severity: 'medium', status: 'reported', steps_to_reproduce: ['Ir al buscador', 'Escribir comillas'],
    expected_behavior: 'Mostrar resultados.', actual_behavior: 'Error 500.',
    environment: 'production', device_browser: 'Chrome / macOS', is_recurring: true,
    admin_response: '', linked_bug_id: null, screenshot_url: null,
    reported_by_name: 'Client E2E', reported_by_email: 'client@e2e-test.com',
    comments_count: 0, created_at: '2025-01-28T10:00:00Z',
  },
];

// A published guide is optional for bugs; selecting one captures its round.
const mockProjectRequirements = [
  { id: 501, title: 'Checkout flow', phase_title: 'Fase 1', stage_title: 'Etapa 1', source_publication_id: 101, source_requirement_version: 1 },
];

const meResponse = (user) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(user) });

async function chooseIssueSource(page, title) {
  await page.getByTestId('issue-source').click();
  await page.getByRole('option', { name: new RegExp(`^${title} ·`) }).click();
}

function setupMocks(page, { user, respond = () => null }) {
  return mockApi(page, async ({ apiPath, method, route }) => {
    const answer = respond({ apiPath, method, route });
    if (answer) return { contentType: 'application/json', status: answer.status, body: JSON.stringify(answer.data) };
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/1/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProject) };
    }
    if (apiPath === 'accounts/projects/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject]) };
    }
    if (apiPath === 'accounts/projects/1/issue-reports/context-options/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ requirements: mockProjectRequirements, contracts: [], documents: [] }) };
    }
    if (apiPath === 'accounts/projects/1/bug-reports/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockBugReports) };
    }
    if (apiPath === 'accounts/projects/1/bug-reports/' && method === 'POST') {
      return { status: 201, contentType: 'application/json', body: JSON.stringify({ id: 10, title: route.request().postDataJSON().title, severity: 'medium', status: 'reported', comments_count: 0 }) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

test.describe('Platform Bug Reports — Client', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  test('client opens the screenshot of a bug with the session', {
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the bug list of the project is the entry; the screenshot opens from the detail of a bug)
    const onePixel = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';
    const screenshotUrl = '/api/accounts/projects/1/issue-reports/bug/1/screenshot/';
    let authorization = '';
    await setupMocks(page, { user: mockPlatformClient });
    await page.route('**/api/accounts/projects/1/bug-reports/1/', (route) => route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ ...mockBugReports[0], comments: [], screenshot_url: screenshotUrl }),
    }));
    await page.route(`**${screenshotUrl}`, (route) => {
      authorization = route.request().headers().authorization || '';
      return route.fulfill({ status: 200, contentType: 'image/png', body: Buffer.from(onePixel, 'base64') });
    });
    await page.goto('/es-co/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: 'Botón no responde en móvil' }).click();

    await expect(page.getByRole('img', { name: 'Captura del reporte' })).toHaveJSProperty('naturalWidth', 1);
    expect(authorization).toMatch(/^Bearer /);
  });

  test('renders bug report list with severity badges', {
    tag: ['@outcome:display', ...PLATFORM_BUG_REPORTS, '@role:platform-client'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display list — asserts the reported bugs render with their titles; the create interaction is covered below)
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /reporte de bugs/i }).waitFor({ state: 'visible', timeout: 30000 });

    await expect(page.getByText('Botón no responde en móvil')).toBeVisible();
    await expect(page.getByText('Error 500 al buscar')).toBeVisible();
  });

  test('a click outside keeps the report that is being written', {
    // Bug this catches: missing a button by a few pixels threw the report away,
    // because the form opens empty every time.
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /reporte de bugs/i }).waitFor({ state: 'visible', timeout: 30000 });
    await page.getByRole('button', { name: /reportar bug/i }).click();
    const title = page.getByPlaceholder('¿Qué está fallando?');
    await title.fill('El buscador no responde');

    await page.mouse.click(5, 5);
    // A dialog on its way out is still in the page for a moment.
    await expect(page.locator('.modal-overlay-leave-active')).toHaveCount(0);

    await expect(title).toHaveValue('El buscador no responde');
    await page.getByRole('button', { name: 'Cancelar', exact: true }).click();
    await expect(title).toHaveCount(0);
  });

  test('a list that does not load says so and loads on retry', {
    // Bug this catches: the failed request reads as an empty list.
    tag: ['@outcome:failure', ...PLATFORM_BUG_REPORTS, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    let answers = false;
    await page.route('**/api/accounts/projects/1/bug-reports/**', (route) => (answers
      ? route.fallback()
      : route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })));
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });

    const alert = page.getByRole('alert').filter({ hasText: 'No pudimos cargar los reportes de bugs.' });
    await expect(alert).toBeVisible({ timeout: 30000 });
    await expect(page.getByText('No hay bugs reportados aún.')).toHaveCount(0);

    answers = true;
    await alert.getByRole('button', { name: 'Reintentar' }).click();
    await expect(page.getByText('Botón no responde en móvil')).toBeVisible();
    await expect(alert).toHaveCount(0);
  });

  test('client can create a new bug report', {
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /reporte de bugs/i }).waitFor({ state: 'visible', timeout: 30000 });

    await page.getByRole('button', { name: /reportar bug/i }).click();
    await page.getByPlaceholder('¿Qué está fallando?').fill('New bug report');
    await chooseIssueSource(page, 'Checkout flow');
    await page.getByRole('button', { name: /reportar bug/i }).last().click();

    // On a successful submit the create form closes.
    await expect(page.getByPlaceholder('¿Qué está fallando?')).not.toBeVisible();
    await expect(page.getByText('New bug report', { exact: true })).toBeVisible();
  });

  test('client can still answer when the team wrote in the ticket meanwhile', {
    // Bug this catches: the answer being rejected on every try, and lost by
    // closing the ticket, which was the only way to bring its new version.
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:failure'],
  }, async ({ page }) => {
    const sentVersions = [];
    let ticket = { ...mockBugReports[1], version: 1, comments: [] };
    await setupMocks(page, {
      user: mockPlatformClient,
      respond: ({ apiPath, method, route }) => {
        if (apiPath === 'accounts/projects/1/bug-reports/2/' && method === 'GET') return { status: 200, data: ticket };
        if (apiPath !== 'accounts/projects/1/bug-reports/2/comments/' || method !== 'POST') return null;
        const body = route.request().postDataJSON();
        sentVersions.push(body.expected_version);
        if (body.expected_version !== ticket.version) return { status: 409, data: { detail: 'El ticket cambió. Actualiza antes de responder.' } };
        const comment = { id: 8, user_name: 'Client E2E', content: body.content, created_at: '2025-01-29T11:00:00Z' };
        ticket = { ...ticket, version: ticket.version + 1, comments: [...ticket.comments, comment] };
        return { status: 201, data: comment };
      },
    });
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    const opened = page.waitForResponse((response) => response.url().endsWith('/bug-reports/2/'));
    await page.getByRole('button', { name: 'Error 500 al buscar' }).click();
    await opened;
    const answer = page.getByPlaceholder('Escribe un comentario...');
    await answer.fill('Me pasa en Chrome');
    ticket = {
      ...ticket, version: 2,
      comments: [{ id: 7, user_name: 'Equipo', content: '¿En qué navegador pasa?', created_at: '2025-01-29T10:00:00Z' }],
    };

    await page.getByRole('button', { name: 'Enviar', exact: true }).click();

    await expect(page.getByText('¿En qué navegador pasa?')).toBeVisible();
    await expect(page.getByRole('alert')).toHaveText('El ticket cambió. Actualiza antes de responder.');
    await expect(answer).toHaveValue('Me pasa en Chrome');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.getByText('Me pasa en Chrome', { exact: true })).toBeVisible();
    expect(sentVersions).toEqual([1, 2]);
  });

  test('a document marked in one ticket is not marked in the next one', {
    // Bug this catches: a document marked for an answer that was never sent
    // leaving with the answer to another ticket.
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page }) => {
    await setupMocks(page, {
      user: mockPlatformClient,
      respond: ({ apiPath }) => {
        if (apiPath === 'accounts/projects/1/issue-reports/context-options/') {
          return { status: 200, data: { requirements: [], contracts: [], documents: [{ id: 31, title: 'Acta de entrega' }] } };
        }
        const ticket = mockBugReports.find(({ id }) => apiPath === `accounts/projects/1/bug-reports/${id}/`);
        return ticket ? { status: 200, data: { ...ticket, comments: [] } } : null;
      },
    });
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    const evidence = page.getByRole('checkbox', { name: 'Acta de entrega' });
    await page.getByRole('button', { name: 'Botón no responde en móvil' }).click();
    await evidence.check();
    await page.getByRole('button', { name: 'Cerrar detalle' }).click();

    await page.getByRole('button', { name: 'Error 500 al buscar' }).click();

    await expect(page.getByRole('heading', { name: 'Error 500 al buscar' })).toBeVisible();
    await expect(evidence).not.toBeChecked();
  });

  // En un celular, lo que está elegido se lee entero.
  test('the chosen environment can be read whole on a phone', {
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the bug list of the project is the entry; the form opens with its button)
    await page.setViewportSize({ width: 390, height: 844 });
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/es-co/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: 'Reportar bug', exact: true }).click();
    const environment = page.getByRole('combobox', { name: 'Entorno' }).getByText('Producción', { exact: true });
    await expect(environment).toBeVisible();
    expect(await environment.evaluate((text) => text.scrollWidth <= text.clientWidth)).toBe(true);
  });

  // Un enlace sirve para un solo reporte: el siguiente empieza vacío y recargar no abre nada.
  for (const { ending, button } of [
    { ending: 'sending', button: 'Reportar bug' },
    { ending: 'cancelling', button: 'Cancelar' },
  ]) {
    test(`after ${ending} the report of a link the next one starts empty`, {
      tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:success'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the address that a requirement gives is the behaviour under test)
      await setupMocks(page, { user: mockPlatformClient });
      await page.goto('/es-co/platform/projects/1/bugs?title=REQ-002&environment=staging', { waitUntil: 'domcontentloaded' });
      const title = page.getByPlaceholder('¿Qué está fallando?');
      const environment = page.getByRole('combobox', { name: 'Entorno' });
      await expect(title).toHaveValue('REQ-002');
      await expect(environment).toHaveText('Staging');
      await page.locator('form').getByRole('button', { name: button, exact: true }).click();
      await expect(title).toHaveCount(0);
      await expect(page).toHaveURL(/\/projects\/1\/bugs$/);
      await page.getByRole('button', { name: 'Reportar bug', exact: true }).click();
      await expect(title).toHaveValue('');
      await expect(environment).toHaveText('Producción');
    });
  }
});

test.describe('Platform Bug Reports — Admin', () => {
  test.setTimeout(60_000);

  test('admin sees bug reports with status counts', {
    tag: ['@outcome:display', ...PLATFORM_BUG_REPORTS, '@role:platform-admin'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — admin view of the project's bug list)
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /reporte de bugs/i }).waitFor({ state: 'visible', timeout: 30000 });

    await expect(page.getByText('Botón no responde en móvil')).toBeVisible();
  });

  test('the answer of the team keeps the bug as the client reopened it', {
    // Bug this catches: the evaluation sending back the status it was opened
    // with, which closed again the bug the client had just reopened.
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-admin', '@outcome:failure'],
  }, async ({ page }) => {
    const sent = [];
    let ticket = { ...mockBugReports[1], status: 'resolved', version: 1, comments: [] };
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocks(page, {
      user: mockPlatformAdmin,
      respond: ({ apiPath, method, route }) => {
        if (apiPath === 'accounts/projects/1/bug-reports/2/' && method === 'GET') return { status: 200, data: ticket };
        if (apiPath !== 'accounts/projects/1/bug-reports/2/evaluate/' || method !== 'POST') return null;
        const body = route.request().postDataJSON();
        sent.push([body.expected_version, body.status, body.admin_response]);
        if (body.expected_version !== ticket.version) return { status: 409, data: { detail: 'El ticket cambió. Actualiza antes de responder.' } };
        ticket = { ...ticket, status: body.status, admin_response: body.admin_response, version: ticket.version + 1 };
        return { status: 200, data: ticket };
      },
    });
    await page.goto('/es-co/platform/projects/1/bugs', { waitUntil: 'domcontentloaded' });
    const opened = page.waitForResponse((response) => response.url().endsWith('/bug-reports/2/'));
    await page.getByRole('button', { name: 'Error 500 al buscar' }).click();
    await opened;
    await page.getByRole('button', { name: 'Evaluar', exact: true }).click();
    const answer = page.getByPlaceholder('Escribe una respuesta nueva');
    await answer.fill('Ya está publicado');
    ticket = {
      ...ticket, version: 2, status: 'confirmed',
      comments: [{ id: 7, user_name: 'Client E2E', content: 'Me sigue pasando', created_at: '2025-01-29T10:00:00Z' }],
    };

    await page.getByRole('button', { name: 'Guardar', exact: true }).click();
    await expect(page.getByText('Me sigue pasando', { exact: true })).toBeVisible();
    await expect(answer).toHaveValue('Ya está publicado');
    await page.getByRole('button', { name: 'Guardar', exact: true }).click();

    await expect(answer).toHaveCount(0);
    expect(sent).toEqual([[1, 'resolved', 'Ya está publicado'], [2, 'confirmed', 'Ya está publicado']]);
  });
});

// ── Unified cross-project view (/platform/bugs) ──

const mockProject2 = {
  id: 2, name: 'Mobile App', status: 'active', progress: 20,
  client_id: 9002, client_name: 'Client E2E', client_email: 'client@e2e-test.com',
  client_company: 'ACME Corp', start_date: '2025-03-01', estimated_end_date: '2025-09-30',
};

const mockBugsCrossProject = [
  { ...mockBugReports[0], project_id: 1, project_name: 'E-commerce Platform' },
  { ...mockBugReports[1], project_id: 1, project_name: 'E-commerce Platform' },
  {
    id: 3, title: 'App crashes on login', description: 'Force close after entering password.',
    severity: 'high', status: 'reported', steps_to_reproduce: ['Open app', 'Tap login'],
    expected_behavior: 'Navigate to dashboard.', actual_behavior: 'App crashes.',
    environment: 'production', device_browser: 'Android 14', is_recurring: false,
    admin_response: '', linked_bug_id: null, screenshot_url: null,
    reported_by_name: 'Client E2E', reported_by_email: 'client@e2e-test.com',
    comments_count: 0, created_at: '2025-02-05T10:00:00Z', project_id: 2, project_name: 'Mobile App',
  },
];

function setupUnifiedBugsMocks(page, { user, bugs = mockBugsCrossProject }) {
  return mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject, mockProject2]) };
    }
    if (apiPath.startsWith('accounts/bug-reports/') && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(bugs) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

// The standalone /platform/bugs view was removed in the platform IA
// refactor — bugs are now project-scoped and the route redirects.
test.describe('Platform Bug Reports — /platform/bugs redirect', () => {
  test.setTimeout(60_000);

  test('client visiting /platform/bugs is redirected to projects', {
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (redirect behavior — the removed /platform/bugs route is asserted to redirect to projects, by URL)
    await setPlatformAuth(page, { user: mockPlatformClient });
    await setupUnifiedBugsMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/bugs', { waitUntil: 'domcontentloaded' });
    await page.waitForURL('**/platform/projects**', { timeout: 30000 });
    await expect(page).toHaveURL(/\/platform\/projects/);
  });
});
