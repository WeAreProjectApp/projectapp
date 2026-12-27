/**
 * E2E tests for platform project data model flow.
 *
 * @flow:platform-project-data-model
 * Covers: admin upload card visibility, JSON template buttons, entity table rendering,
 *         JSON validation errors, successful upload, client role access guard,
 *         empty state for both roles, and the texts in English.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PLATFORM_PROJECT_DATA_MODEL } from '../helpers/flow-tags.js';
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

const mockEntities = [
  {
    id: 1, name: 'User', description: 'Platform user account',
    key_fields: 'id, email, role', relationship: 'has many Orders',
  },
  {
    id: 2, name: 'Order', description: 'Purchase transaction',
    key_fields: 'id, total, status', relationship: 'belongs to User',
  },
];

const mockTemplate = {
  entities: [
    { name: 'ExampleEntity', description: 'Description', keyFields: 'id, name', relationship: 'belongs to X' },
  ],
};

const meResponse = (user) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(user) });

/** `failure` answers instead of the entities address, for the test that needs one of its calls to fail. */
function setupMocks(page, { user, entities = mockEntities, failure = () => null } = {}) {
  return mockApi(page, async ({ apiPath, method }) => {
    const failed = apiPath === 'accounts/projects/1/data-model-entities/' ? failure(method) : null;
    if (failed) return { status: failed.status, contentType: 'application/json', body: JSON.stringify(failed.data) };
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/1/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProject) };
    }
    if (apiPath === 'accounts/projects/1/data-model-entities/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(entities) };
    }
    if (apiPath === 'accounts/projects/1/data-model-entities/' && method === 'POST') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockEntities) };
    }
    if (apiPath === 'accounts/projects/1/data-model-entities/template/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockTemplate) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

// ─── Admin role ────────────────────────────────────────────────────────────────

test.describe('Platform Data Model — Admin', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformAdmin });
  });

  test('renders upload card with template buttons', {
    tag: ['@outcome:display', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await expect(page.getByRole('button', { name: /copiar plantilla/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /descargar plantilla/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).toBeVisible();
  });

  test('renders entity table with rows loaded from API', {
    tag: ['@outcome:display', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await expect(page.getByRole('cell', { name: 'User', exact: true })).toBeVisible();
    await expect(page.getByRole('cell', { name: 'Order', exact: true })).toBeVisible();
    await expect(page.getByText('Platform user account')).toBeVisible();
    await expect(page.getByText('has many Orders')).toBeVisible();
  });

  test('shows parse error when JSON has no entities key', {
    tag: ['@outcome:error', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await page.getByPlaceholder(/entities/i).fill('{"wrong": []}');
    await expect(page.getByText(/debe contener una clave.*entities/i)).toBeVisible();
    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).toBeDisabled();

    // Bug caught: a list where the server takes a text was found out only after uploading.
    await page.getByPlaceholder(/entities/i).fill('{"entities": [{"name": "User"}, {"name": "Order", "keyFields": ["id"]}]}');
    await expect(page.getByText('La entidad #2: "keyFields" tiene que ser un texto.')).toBeVisible();
    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).toBeDisabled();
  });

  test('shows parse error when JSON is syntactically invalid', {
    tag: ['@outcome:error', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await page.getByPlaceholder(/entities/i).fill('{not valid json}');
    await expect(page.getByText(/JSON inválido/i)).toBeVisible();
    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).toBeDisabled();
  });

  test('shows entity count preview and enables submit for valid JSON', {
    tag: [...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    const validJson = JSON.stringify({ entities: [{ name: 'Product', description: 'A product', keyFields: 'id', relationship: '' }] });
    await page.getByPlaceholder(/entities/i).fill(validJson);

    await expect(page.getByText(/1 entidad/i)).toBeVisible();
    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).toBeEnabled();
  });

  test('uploads valid JSON and shows success banner', {
    tag: [...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    const validJson = JSON.stringify({ entities: [{ name: 'Product', description: 'A product', keyFields: 'id', relationship: '' }] });
    await page.getByPlaceholder(/entities/i).fill(validJson);
    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).toBeEnabled();

    const uploadResponse = page.waitForResponse(
      (res) => res.url().includes('data-model-entities/') && res.request().method() === 'POST',
    );
    await page.getByRole('button', { name: /subir modelo de datos/i }).click();
    await uploadResponse;

    await expect(page.getByText(/modelo de datos actualizado correctamente/i)).toBeVisible();
  });

  test('shows empty state with admin hint when no entities exist', {
    tag: ['@outcome:display', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin, entities: [] });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await expect(page.getByText(/no hay modelo de datos/i)).toBeVisible();
    await expect(page.getByText(/sube un JSON/i)).toBeVisible();
  });

  test('copy template button changes label to Copiado after click', {
    tag: [...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    // Grant clipboard write permission and mock clipboard API
    await page.context().grantPermissions(['clipboard-read', 'clipboard-write']);
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await page.getByRole('button', { name: /copiar plantilla/i }).click();

    await expect(page.getByRole('button', { name: /copiado/i })).toBeVisible();
  });

  test('says that the template was not copied when the browser does not allow it', {
    tag: ['@outcome:error', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    // Bug caught: the button did nothing, and what got pasted was whatever had been copied before.
    await page.addInitScript(() => {
      Object.defineProperty(navigator, 'clipboard', {
        configurable: true, value: { writeText: () => Promise.reject(new Error('denied')) },
      });
    });
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await page.getByRole('button', { name: 'Copiar plantilla', exact: true }).click();

    await expect(page.getByRole('alert').filter({ hasText: 'No pudimos copiar la plantilla. Puedes descargarla.' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Copiar plantilla', exact: true })).toBeVisible();
  });

  test('download template button triggers template API call', {
    tag: [...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    const templateRequest = page.waitForRequest(
      (req) => req.url().includes('data-model-entities/template/') && req.method() === 'GET',
    );
    await page.getByRole('button', { name: /descargar plantilla/i }).click();
    await templateRequest;
    // Download was triggered (no error thrown — page still functional)
    await expect(page.getByRole('heading', { name: 'Modelo de datos', exact: true })).toBeVisible();
  });

  test('shows error message when upload returns server error', {
    tag: ['@outcome:error', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(mockPlatformAdmin);
      if (apiPath === 'accounts/projects/1/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProject) };
      }
      if (apiPath === 'accounts/projects/1/data-model-entities/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
      }
      if (apiPath === 'accounts/projects/1/data-model-entities/' && method === 'POST') {
        return { status: 400, contentType: 'application/json', body: JSON.stringify({ detail: 'Invalid entities data.' }) };
      }
      if (apiPath === 'accounts/projects/1/data-model-entities/template/' && method === 'GET') {
        return { status: 500, contentType: 'application/json', body: '{}' };
      }
      if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
      }
      return null;
    });
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    const validJson = JSON.stringify({ entities: [{ name: 'Producto', description: '', keyFields: 'id', relationship: '' }] });
    await page.getByPlaceholder(/entities/i).fill(validJson);
    await page.getByRole('button', { name: /subir modelo de datos/i }).click();

    // Bug caught: the error replaced the whole page, and the model that was written went out of sight.
    await expect(page.getByText('Invalid entities data.', { exact: true })).toBeVisible({ timeout: 10_000 });
    await expect(page.getByPlaceholder(/entities/i)).toHaveValue(validJson);

    // Bug caught: a template that could not be fetched said nothing, or took the reason of the upload away.
    await page.getByRole('button', { name: /copiar plantilla/i }).click();
    await expect(page.getByText('No pudimos obtener la plantilla.')).toBeVisible();
    await expect(page.getByText('Invalid entities data.', { exact: true })).toBeVisible();
  });
});

// ─── Client role ───────────────────────────────────────────────────────────────

test.describe('Platform Data Model — Client', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  test('upload card is not rendered for client role', {
    tag: [...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await expect(page.getByRole('button', { name: /subir modelo de datos/i })).not.toBeVisible();
    await expect(page.getByRole('button', { name: /copiar plantilla/i })).not.toBeVisible();
  });

  test('client sees entity table when entities exist', {
    tag: ['@outcome:display', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await expect(page.getByRole('cell', { name: 'User', exact: true })).toBeVisible();
    await expect(page.getByRole('cell', { name: 'Order', exact: true })).toBeVisible();
  });

  test('client sees empty state without admin hint when no entities exist', {
    tag: ['@outcome:display', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocks(page, { user: mockPlatformClient, entities: [] });
    await page.goto('/es-co/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'Modelo de datos', exact: true }).waitFor({ state: 'visible', timeout: 30_000 });

    await expect(page.getByText(/no hay modelo de datos/i)).toBeVisible();
    await expect(page.getByText(/sube un JSON/i)).not.toBeVisible();
  });
});

// ─── In English ────────────────────────────────────────────────────────────────

test.describe('Platform Data Model — in English', () => {
  test.setTimeout(60_000);

  test('client with the portal in English reads the failed load and then the table in English', {
    tag: ['@outcome:error', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-client'],
  }, async ({ page }) => {
    // Bug caught: this screen spoke Spanish to a client who has the portal in English.
    let down = true;
    await setPlatformAuth(page, { user: mockPlatformClient });
    await setupMocks(page, { user: mockPlatformClient, failure: () => (down ? { status: 500, data: {} } : null) });
    await page.goto('/en-us/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await expect(page.getByText('We could not load the data model.')).toBeVisible({ timeout: 30_000 });

    down = false;
    await page.getByRole('button', { name: 'Retry', exact: true }).click();

    await expect(page.getByRole('heading', { name: 'Data model', exact: true })).toBeVisible();
    await expect(page.getByRole('columnheader')).toHaveText(['Entity', 'Description', 'Key fields', 'Relationship']);
    await expect(page.getByRole('cell', { name: 'has many Orders', exact: true })).toBeVisible();
  });

  test('admin reads in English which entity the server refused, and that the next try was stored', {
    tag: ['@outcome:error', ...PLATFORM_PROJECT_DATA_MODEL, '@role:platform-admin'],
  }, async ({ page }) => {
    // Bug caught: the sentence lost the entity, the field or the reason that the server answered.
    const reason = 'Ensure this field has no more than 300 characters.';
    let refuses = true;
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocks(page, {
      user: mockPlatformAdmin, entities: [],
      failure: (method) => (refuses && method === 'POST' ? { status: 400, data: { entities: { 1: { name: [reason] } } } } : null),
    });
    await page.goto('/en-us/platform/projects/1/data-model', { waitUntil: 'domcontentloaded' });
    await expect(page.getByText('This project does not have a data model yet.')).toBeVisible({ timeout: 30_000 });

    await page.getByPlaceholder(/entities/i).fill('{"entities": [{"name": "User"}, {"name": "Order"}]}');
    await expect(page.getByText('2 entities found: User, Order', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Upload data model', exact: true }).click();
    await expect(page.getByText(`Entity #2, in "name": ${reason}`, { exact: true })).toBeVisible();

    refuses = false;
    await page.getByRole('button', { name: 'Upload data model', exact: true }).click();
    await expect(page.getByText('Data model updated.', { exact: true })).toBeVisible();
    await expect(page.getByRole('cell', { name: 'Order', exact: true })).toBeVisible();
  });
});
