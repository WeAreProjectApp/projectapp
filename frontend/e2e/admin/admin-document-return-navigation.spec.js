/**
 * Context-preserving return navigation for the document editor.
 *
 * @flow:admin-document-edit
 * Covers: complete list URL in the editor backlink, browser Back parity,
 *         page/card focus restoration, contextual labels, and safe fallback.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { waitForNuxtApp } from '../helpers/navigation.js';
import { ADMIN_DOCUMENT_EDIT } from '../helpers/flow-tags.js';

test.setTimeout(60_000);

const json = (body) => ({
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify(body),
});

const authCheck = json({ user: { username: 'admin', is_staff: true } });
const folder = {
  id: 7,
  name: 'Contratos',
  slug: 'contratos',
  parent: null,
  order: 0,
  is_archived: true,
  document_count: 13,
  children_count: 0,
  active_document_count: 0,
  active_children_count: 0,
  archived_document_count: 13,
  archived_children_count: 0,
};
const documents = Array.from({ length: 13 }, (_, index) => ({
  id: index + 1,
  title: `Contrato ${String(index + 1).padStart(2, '0')}`,
  status: 'draft',
  content_markdown: '# Contrato',
  client_name: 'ACME',
  created_at: '2026-08-01T10:00:00Z',
  archived_at: '2026-08-20T10:00:00Z',
  is_archived: true,
  folder: folder.id,
  folder_name: folder.name,
  tag_details: [{ id: 3, name: 'Legal', color: 'blue' }],
}));

async function installDocumentApi(page) {
  await mockApi(page, async ({ apiPath }) => {
    if (apiPath === 'auth/check/') return authCheck;
    if (apiPath === 'documents/counts/') {
      return json({
        documents: { active: 0, archived: 13, unfiled_active: 0, unfiled_archived: 0 },
        folders: { active: 0, archived: 1 },
      });
    }
    if (apiPath === 'documents/13/detail/') return json(documents[12]);
    if (apiPath === 'documents/') return json(documents);
    if (apiPath === 'document-folders/') return json([folder]);
    if (apiPath === 'document-tags/') return json([{ id: 3, name: 'Legal', color: 'blue' }]);
    return null;
  });
}

function expectListContext(page, expected) {
  return expect.poll(() => {
    const url = new URL(page.url());
    return Object.fromEntries([...url.searchParams.entries()].filter(([key]) => key in expected));
  }).toEqual(expected);
}

test.describe('Admin Document Return Navigation', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-token',
      userAuth: { id: 8713, role: 'admin', is_staff: true },
    });
    await installDocumentApi(page);
  });

  test('the editor link restores a complete search context', {
    tag: [...ADMIN_DOCUMENT_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await page.goto('/panel/documents?folder=7&scope=archived&tags=3&order=oldest&view=grid');
    await page.waitForLoadState('domcontentloaded');
    await page.getByRole('searchbox').fill('Contrato');
    await page.getByRole('button', { name: 'Página siguiente' }).click();
    await expect(page.getByTestId('document-card-open-13')).toBeVisible();
    await page.getByTestId('document-card-open-13').click();

    const backLink = page.getByRole('link', { name: 'Volver a resultados de «Contrato»' }).first();
    await expect(backLink).toBeVisible();
    await backLink.click();

    await expectListContext(page, {
      folder: '7', scope: 'archived', tags: '3', q: 'Contrato',
      order: 'oldest', view: 'grid', page: '2', focus: '13',
    });
    await expect(page.getByTestId('document-card-open-13')).toBeFocused();
  });

  test('browser Back restores the archived folder page', {
    tag: [...ADMIN_DOCUMENT_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await page.goto('/panel/documents?folder=7&scope=archived&view=grid&page=2');
    await page.waitForLoadState('domcontentloaded');
    await page.getByTestId('document-card-open-13').click();
    await expect(page.getByRole('link', {
      name: 'Volver a «Contratos» (archivados)',
    }).first()).toBeVisible();

    await page.goBack({ waitUntil: 'domcontentloaded' });

    await expectListContext(page, {
      folder: '7', scope: 'archived', view: 'grid', page: '2',
    });
    await expect(page.getByTestId('document-card-open-13')).toBeVisible();
  });

  test('an untrusted origin falls back to Documents', {
    tag: [...ADMIN_DOCUMENT_EDIT, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    await page.goto('/panel/documents/13/edit?from=https%3A%2F%2Fevil.example%2Fsteal');

    const backLink = page.getByRole('link', { name: 'Volver a Documentos' }).first();
    // En un worker frío esta ruta grande puede compilar después de `goto`;
    // esperamos la señal de hidratación sin usar networkidle.
    await expect(backLink).toBeVisible({ timeout: 30_000 });
    const href = await backLink.getAttribute('href');
    expect(new URL(href, page.url()).pathname).toMatch(/\/panel\/documents\/?$/);
    await backLink.click();
    await expect(page).toHaveURL(/\/panel\/documents\/?$/);
  });
});

const activeFolder = {
  ...folder,
  id: 9,
  name: 'Destino de QA',
  slug: 'destino-de-qa',
  order: 1,
  is_archived: false,
  document_count: 2,
  active_document_count: 2,
  archived_document_count: 0,
};

const activeDocuments = documents.slice(0, 2).map((document, index) => ({
  ...document,
  id: index + 31,
  title: 'Documento activo ' + (index + 1),
  folder: activeFolder.id,
  folder_name: activeFolder.name,
  is_archived: false,
  archived_at: null,
  document_type_code: 'markdown',
}));

async function installActiveReturnApi(page) {
  await mockApi(page, ({ apiPath, route }) => {
    if (apiPath === 'auth/check/') return authCheck;
    if (apiPath === 'document-folders/') return json([folder, activeFolder]);
    if (apiPath === 'documents/counts/') {
      return json({
        documents: { active: 2, archived: 13, unfiled_active: 0, unfiled_archived: 0 },
        folders: { active: 1, archived: 1 },
      });
    }
    if (apiPath === 'documents/browse/') {
      const params = new URL(route.request().url()).searchParams;
      if (params.get('scope') === 'archived') return json(documents);
      return json(params.get('folder') === String(activeFolder.id) ? activeDocuments : []);
    }
    const document = activeDocuments.find(item => apiPath === 'documents/' + item.id + '/detail/');
    return document ? json(document) : null;
  });
}

async function holdActiveListQuery(page) {
  await waitForNuxtApp(page);
  return page.evaluateHandle(() => {
    const router = document.getElementById('__nuxt').__vue_app__.config.globalProperties.$router;
    let release;
    let pendingFolder;
    const pending = new Promise(resolve => { release = resolve; });
    const stop = router.beforeEach((to, from) => {
      if (to.path !== from.path || from.query.scope !== 'archived' || to.query.scope) return;
      pendingFolder = to.query.folder;
      return pending;
    });
    return {
      pendingFolder: () => pendingFolder,
      release: () => {
        stop();
        release();
      },
    };
  });
}

async function expectEditorReturnsToActiveFolder(page, view) {
  const openPrefix = view === 'grid' ? 'document-card-open-' : 'document-open-';
  const rowPrefix = view === 'grid' ? 'document-card-' : 'document-row-';
  const openedDocument = activeDocuments[0];
  const opener = page.getByTestId(openPrefix + openedDocument.id);
  await opener.click();

  await expect(page.getByTestId('doc-editor-header')).toBeVisible();
  const from = new URL(new URL(page.url()).searchParams.get('from'), page.url());
  expect(from.searchParams.get('folder')).toBe(String(activeFolder.id));
  expect(from.searchParams.get('scope') ?? 'active').toBe('active');
  expect(from.searchParams.get('view') ?? 'list').toBe(view);
  expect(from.searchParams.get('focus')).toBe(String(openedDocument.id));

  const back = page.getByRole('link', { name: 'Volver a «Destino de QA»', exact: true }).first();
  const destinationBrowse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === '/api/documents/browse/'
      && url.searchParams.get('folder') === String(activeFolder.id)
      && url.searchParams.get('scope') === 'active';
  });
  await back.click();
  expect((await destinationBrowse).status()).toBe(200);
  await expectListContext(page, { folder: String(activeFolder.id), focus: String(openedDocument.id) });
  await expect(page.getByTestId('doc-state-active')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByTestId('doc-view-' + view)).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByTestId('folder-header-name')).toHaveText(activeFolder.name);
  const rows = page.getByTestId(new RegExp('^' + rowPrefix + '\\d+$'));
  await expect.poll(() => rows.evaluateAll(elements => elements.map(element => element.dataset.testid)))
    .toEqual(activeDocuments.map(document => rowPrefix + document.id));
  await expect(opener).toBeFocused();
}

test.describe('Admin Document Active Return', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-token',
      userAuth: { id: 8713, role: 'admin', is_staff: true, is_superuser: false },
    });
    await installActiveReturnApi(page);
  });

  test('returns to the active destination after leaving archived', {
    tag: [...ADMIN_DOCUMENT_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the archived folder is the saved starting state)
    await page.goto('/panel/documents?folder=7&scope=archived', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('document-row-1')).toBeVisible();
    const heldRoute = await holdActiveListQuery(page);
    try {
      await page.getByTestId('doc-state-active').click();
      await page.getByTestId('folder-panel').getByText(activeFolder.name, { exact: true }).click();
      await expect.poll(() => heldRoute.evaluate(gate => gate.pendingFolder())).toBe(String(activeFolder.id));
      const previousQuery = new URL(page.url()).searchParams;
      expect(previousQuery.get('folder')).toBe(String(folder.id));
      expect(previousQuery.get('scope')).toBe('archived');

      await expectEditorReturnsToActiveFolder(page, 'list');
    } finally {
      await heldRoute.evaluate(gate => gate.release());
      await heldRoute.dispose();
    }
  });

  test('returns to the ordinary active gallery', {
    tag: [...ADMIN_DOCUMENT_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // quality: allow-deep-link (an existing active folder in gallery view is the control)
    await page.goto('/panel/documents?folder=9&view=grid', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('doc-state-active')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('doc-view-grid')).toHaveAttribute('aria-selected', 'true');

    await expectEditorReturnsToActiveFolder(page, 'grid');
  });
});
