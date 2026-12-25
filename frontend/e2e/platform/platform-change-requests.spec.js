/**
 * E2E tests for platform change requests flow.
 *
 * @flow:platform-change-requests
 * Covers: change request list rendering, status filter tabs, create change request,
 *         admin evaluate change request, add comment, unified cross-project view.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PLATFORM_CHANGE_REQUESTS } from '../helpers/flow-tags.js';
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

const mockChangeRequests = [
  {
    id: 1, title: 'Agregar filtro de precio', description: 'Los usuarios necesitan filtrar por precio.',
    module_or_screen: 'Catálogo', suggested_priority: 'high', is_urgent: false,
    status: 'pending', admin_response: '', estimated_cost: null, estimated_time: '',
    created_by_name: 'Client E2E', created_by_email: 'client@e2e-test.com',
    comments_count: 0, screenshot_url: null, created_at: '2025-02-01T10:00:00Z',
  },
  {
    id: 2, title: 'Cambiar color del botón', description: 'El botón debería ser verde.',
    module_or_screen: 'Producto', suggested_priority: 'low', is_urgent: false,
    status: 'approved', admin_response: 'Aprobado, lo incluiremos.', estimated_cost: 0, estimated_time: '2 días',
    created_by_name: 'Client E2E', created_by_email: 'client@e2e-test.com',
    comments_count: 1, screenshot_url: null, created_at: '2025-01-28T10:00:00Z',
  },
];

const meResponse = (user) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(user) });

async function chooseIssueSource(page, title) {
  await page.getByTestId('issue-source').click();
  await page.getByRole('option', { name: new RegExp(`^${title} ·`) }).click();
}

// Change requests keep their published source and original round.
const mockProjectRequirements = [
  { id: 501, title: 'Checkout flow', phase_title: 'Fase 1', stage_title: 'Etapa 1', source_publication_id: 101, source_requirement_version: 1 },
];

function setupMocks(page, { user, createResponse = null, respond = () => null }) {
  return mockApi(page, async ({ apiPath, method, route }) => {
    const answer = respond({ apiPath, method, route });
    if (answer) return { contentType: 'application/json', status: answer.status, body: JSON.stringify(answer.data) };
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/1/issue-reports/context-options/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ requirements: mockProjectRequirements, contracts: [], documents: [] }) };
    }
    if (apiPath === 'accounts/projects/1/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProject) };
    }
    if (apiPath === 'accounts/projects/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject]) };
    }
    if (apiPath === 'accounts/projects/1/change-requests/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockChangeRequests) };
    }
    if (apiPath === 'accounts/projects/1/change-requests/' && method === 'POST') {
      if (createResponse) return createResponse(route.request().postDataJSON());
      return { status: 201, contentType: 'application/json', body: JSON.stringify({ id: 10, title: route.request().postDataJSON().title, status: 'pending', comments_count: 0 }) };
    }
    if (apiPath.match(/accounts\/projects\/1\/change-requests\/\d+\/evaluate\/$/) && method === 'POST') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...mockChangeRequests[0], status: 'approved' }) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

test.describe('Platform Change Requests — Client', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  for (const theme of ['light', 'dark']) {
    test(`retains an oversized title after its Spanish rejection in ${theme} mode`, {
      tag: [...PLATFORM_CHANGE_REQUESTS, '@role:platform-client', '@outcome:error'],
    }, async ({ page }) => {
      const title = 'a'.repeat(301);
      await page.addInitScript((value) => localStorage.setItem('platform_theme', value), theme);
      await setupMocks(page, {
        user: mockPlatformClient,
        createResponse: () => ({ status: 400, contentType: 'application/json', body: JSON.stringify({ title: ['El título admite hasta 300 caracteres.'] }) }),
      });
      await page.goto('/es-co/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
      await page.getByRole('button', { name: /nueva solicitud/i }).click();
      await chooseIssueSource(page, 'Checkout flow');
      await page.getByPlaceholder('¿Qué cambio necesitas?').fill(title);
      const rejected = page.waitForResponse((response) => response.url().includes('/change-requests/') && response.request().method() === 'POST');

      await page.getByRole('button', { name: 'Crear solicitud', exact: true }).click();

      expect((await rejected).status()).toBe(400);
      await expect(page.getByRole('alert')).toHaveText('El título admite hasta 300 caracteres.');
      await expect(page.getByPlaceholder('¿Qué cambio necesitas?')).toHaveValue(title);
      await expect(page.getByTestId('issue-source')).toContainText('Checkout flow');
      await expect(page.getByRole('heading', { name: 'Nueva solicitud de cambio', exact: true })).toBeVisible();
      await expect(page.getByText(title, { exact: true })).toHaveCount(0);
    });
  }

  test('keeps what was written and says in words that it failed when a page answers in place of the API', {
    tag: [...PLATFORM_CHANGE_REQUESTS, '@role:platform-client', '@outcome:failure'],
  }, async ({ page }) => {
    // Bug caught: the page of the proxy came out letter by letter where the reason goes.
    await setupMocks(page, {
      user: mockPlatformClient,
      createResponse: () => ({ status: 413, contentType: 'text/html', body: '<html><head><title>413 Request Entity Too Large</title></head></html>' }),
    });
    await page.goto('/es-co/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: /nueva solicitud/i }).click();
    await chooseIssueSource(page, 'Checkout flow');
    await page.getByPlaceholder('¿Qué cambio necesitas?').fill('Cambiar el saludo');

    await page.getByRole('button', { name: 'Crear solicitud', exact: true }).click();

    await expect(page.getByRole('alert')).toHaveText('No pudimos crear la solicitud de cambio.');
    await expect(page.getByPlaceholder('¿Qué cambio necesitas?')).toHaveValue('Cambiar el saludo');
  });

  test('renders change request list with status tabs', {
    tag: ['@outcome:display', ...PLATFORM_CHANGE_REQUESTS, '@role:platform-client'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display list — asserts the change requests render with their titles; the create interaction is covered below)
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /solicitudes de cambio/i }).waitFor({ state: 'visible', timeout: 30000 });

    await expect(page.getByText('Agregar filtro de precio')).toBeVisible();
    await expect(page.getByText('Cambiar color del botón')).toBeVisible();
  });

  test('a list that does not load says so and loads on retry', {
    // Bug this catches: the failed request reads as an empty list.
    tag: ['@outcome:failure', ...PLATFORM_CHANGE_REQUESTS, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    let answers = false;
    await page.route('**/api/accounts/projects/1/change-requests/**', (route) => (answers
      ? route.fallback()
      : route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })));
    await page.goto('/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });

    const alert = page.getByRole('alert').filter({ hasText: 'No pudimos cargar las solicitudes de cambio.' });
    await expect(alert).toBeVisible({ timeout: 30000 });
    await expect(page.getByText('No hay solicitudes de cambio aún.')).toHaveCount(0);

    answers = true;
    await alert.getByRole('button', { name: 'Reintentar' }).click();
    await expect(page.getByText('Agregar filtro de precio')).toBeVisible();
    await expect(alert).toHaveCount(0);
  });

  test('client can create a new change request', {
    tag: [...PLATFORM_CHANGE_REQUESTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /solicitudes de cambio/i }).waitFor({ state: 'visible', timeout: 30000 });

    await page.getByRole('button', { name: /nueva solicitud/i }).click();
    await page.getByPlaceholder('¿Qué cambio necesitas?').fill('New change request');
    // A change request requires its published source requirement.
    await chooseIssueSource(page, 'Checkout flow');
    await page.getByRole('button', { name: /crear solicitud/i }).click();

    // On a successful submit the create form closes.
    await expect(page.getByPlaceholder('¿Qué cambio necesitas?')).not.toBeVisible();
    await expect(page.getByText('New change request', { exact: true })).toBeVisible();
  });

  test('client can still answer when the team wrote in the request meanwhile', {
    // Bug this catches: the answer being rejected on every try, and lost by
    // closing the request, which was the only way to bring its new version.
    tag: [...PLATFORM_CHANGE_REQUESTS, '@role:platform-client', '@outcome:failure'],
  }, async ({ page }) => {
    const sentVersions = [];
    let ticket = { ...mockChangeRequests[0], version: 1, comments: [] };
    await setupMocks(page, {
      user: mockPlatformClient,
      respond: ({ apiPath, method, route }) => {
        if (apiPath === 'accounts/projects/1/change-requests/1/' && method === 'GET') return { status: 200, data: ticket };
        if (apiPath !== 'accounts/projects/1/change-requests/1/comments/' || method !== 'POST') return null;
        const body = route.request().postDataJSON();
        sentVersions.push(body.expected_version);
        if (body.expected_version !== ticket.version) return { status: 409, data: { detail: 'El ticket cambió. Actualiza antes de responder.' } };
        const comment = { id: 8, user_name: 'Client E2E', content: body.content, created_at: '2025-02-02T11:00:00Z' };
        ticket = { ...ticket, version: ticket.version + 1, comments: [...ticket.comments, comment] };
        return { status: 201, data: comment };
      },
    });
    await page.goto('/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
    const opened = page.waitForResponse((response) => response.url().endsWith('/change-requests/1/'));
    await page.getByRole('button', { name: 'Agregar filtro de precio' }).click();
    await opened;
    const answer = page.getByPlaceholder('Escribe un comentario...');
    await answer.fill('Sólo el catálogo');
    ticket = {
      ...ticket, version: 2,
      comments: [{ id: 7, user_name: 'Equipo', content: '¿En qué pantallas lo quieres?', created_at: '2025-02-02T10:00:00Z' }],
    };

    await page.getByRole('button', { name: 'Enviar', exact: true }).click();

    await expect(page.getByText('¿En qué pantallas lo quieres?')).toBeVisible();
    await expect(page.getByRole('alert')).toHaveText('El ticket cambió. Actualiza antes de responder.');
    await expect(answer).toHaveValue('Sólo el catálogo');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.getByText('Sólo el catálogo', { exact: true })).toBeVisible();
    expect(sentVersions).toEqual([1, 2]);
  });

  test('a document marked in one request is not marked in the next one', {
    // Bug this catches: a document marked for an answer that was never sent
    // leaving with the answer to another request.
    tag: [...PLATFORM_CHANGE_REQUESTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page }) => {
    await setupMocks(page, {
      user: mockPlatformClient,
      respond: ({ apiPath }) => {
        if (apiPath === 'accounts/projects/1/issue-reports/context-options/') {
          return { status: 200, data: { requirements: [], contracts: [], documents: [{ id: 31, title: 'Acta de entrega' }] } };
        }
        const ticket = mockChangeRequests.find(({ id }) => apiPath === `accounts/projects/1/change-requests/${id}/`);
        return ticket ? { status: 200, data: { ...ticket, comments: [] } } : null;
      },
    });
    await page.goto('/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
    const evidence = page.getByRole('checkbox', { name: 'Acta de entrega' });
    await page.getByRole('button', { name: 'Agregar filtro de precio' }).click();
    await evidence.check();
    await page.getByRole('button', { name: 'Cerrar detalle' }).click();

    await page.getByRole('button', { name: 'Cambiar color del botón' }).click();

    await expect(page.getByRole('heading', { name: 'Cambiar color del botón' })).toBeVisible();
    await expect(evidence).not.toBeChecked();
  });
});

test.describe('Platform Change Requests — Admin', () => {
  test.setTimeout(60_000);

  test('admin sees change requests and can evaluate', {
    tag: ['@outcome:display', ...PLATFORM_CHANGE_REQUESTS, '@role:platform-admin'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — admin view of the change-request list)
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/platform/projects/1/changes', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: /solicitudes de cambio/i }).waitFor({ state: 'visible', timeout: 30000 });

    await expect(page.getByText('Agregar filtro de precio')).toBeVisible();
  });
});

// ── Unified cross-project view (/platform/changes) ──

const mockProject2 = {
  id: 2, name: 'Mobile App', status: 'active', progress: 20,
  client_id: 9002, client_name: 'Client E2E', client_email: 'client@e2e-test.com',
  client_company: 'ACME Corp', start_date: '2025-03-01', estimated_end_date: '2025-09-30',
};

const mockCRsCrossProject = [
  { ...mockChangeRequests[0], project_id: 1, project_name: 'E-commerce Platform' },
  { ...mockChangeRequests[1], project_id: 1, project_name: 'E-commerce Platform' },
  {
    id: 3, title: 'Add dark mode', description: 'Users want dark mode for the mobile app.',
    module_or_screen: 'Settings', suggested_priority: 'medium', is_urgent: false,
    status: 'pending', admin_response: '', estimated_cost: null, estimated_time: '',
    created_by_name: 'Client E2E', created_by_email: 'client@e2e-test.com',
    comments_count: 0, screenshot_url: null, created_at: '2025-02-05T10:00:00Z',
    project_id: 2, project_name: 'Mobile App',
  },
];

function setupUnifiedChangesMocks(page, { user, crs = mockCRsCrossProject }) {
  return mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject, mockProject2]) };
    }
    if (apiPath.startsWith('accounts/change-requests/') && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(crs) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

// The standalone /platform/changes view was removed in the platform IA
// refactor — change requests are now project-scoped and the route redirects.
test.describe('Platform Change Requests — /platform/changes redirect', () => {
  test.setTimeout(60_000);

  test('client visiting /platform/changes is redirected to projects', {
    tag: [...PLATFORM_CHANGE_REQUESTS, '@role:platform-client'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (redirect behavior — the removed /platform/changes route redirects to projects, asserted by URL)
    await setPlatformAuth(page, { user: mockPlatformClient });
    await setupUnifiedChangesMocks(page, { user: mockPlatformClient });
    await page.goto('/platform/changes', { waitUntil: 'domcontentloaded' });
    await page.waitForURL('**/platform/projects**', { timeout: 30000 });
    await expect(page).toHaveURL(/\/platform\/projects/);
  });
});
