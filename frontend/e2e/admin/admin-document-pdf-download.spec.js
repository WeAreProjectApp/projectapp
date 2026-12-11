/**
 * E2E tests for downloading a Document as a branded PDF from the editor.
 *
 * @flow:admin-document-pdf-download
 * @flow:admin-document-pdf-preview
 * Covers: the line that names the pages the PDF will bring reacting to the
 *         cover checkboxes, the download asking which version to build when
 *         there are unsaved changes (guardar y descargar / descargar lo
 *         guardado / seguir editando), and the download going straight through
 *         on a clean form.
 */
import { readFile } from 'node:fs/promises';
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { pdfFixture } from '../helpers/pdf.js';
import { textContrast } from '../helpers/text-contrast.js';
import { contrastRatio } from '../../utils/themeContrast.js';
import { ADMIN_DOCUMENT_PDF_DOWNLOAD, ADMIN_DOCUMENT_PDF_PREVIEW } from '../helpers/flow-tags.js';

const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });

const authCheck = json({ user: { username: 'admin', is_staff: true } });

const mockDocument = {
  id: 1,
  title: 'Contrato de Servicios',
  status: 'draft',
  content_markdown: '# Contrato\n\nEste es el contenido.',
  client: null,
  client_display_name: '',
  project: null,
  language: 'es',
  template_style: 'professional',
  include_portada: true,
  include_subportada: true,
  include_contraportada: true,
  updated_at: '2026-08-18T10:00:00Z',
};

function baseHandler(extra = () => null, document = mockDocument) {
  return async (ctx) => {
    const { apiPath } = ctx;
    const fromExtra = await extra(ctx);
    if (fromExtra) return fromExtra;
    if (apiPath === 'auth/check/') return authCheck;
    if (apiPath === 'documents/1/detail/') return json(document);
    if (apiPath === 'accounting/projects/') return json({ results: [] });
    if (apiPath === 'document-folders/') return json([]);
    if (apiPath === 'document-tags/') return json([]);
    if (apiPath.startsWith('accounts/saved-filter-tabs')) return json([]);
    if (apiPath === 'proposals/client-profiles/status-counts/') {
      return json({ all: 0, active: 0, orphans: 0, archived: 0 });
    }
    if (apiPath === 'proposals/client-profiles/') return json([]);
    return null;
  };
}

/** El PDF lo arma el backend; acá sólo interesa QUÉ pidió el navegador. */
function pdfStub(calls) {
  return ({ apiPath, method, route }) => {
    if (apiPath !== 'documents/1/pdf/' || method !== 'GET') return null;
    calls.push(route.request().url());
    return { status: 200, contentType: 'application/pdf', body: '%PDF-1.4 fake' };
  };
}

const editorPdfPath = `/api/documents/${mockDocument.id}/pdf/`;

function routeEditorPdf(page, operations, respond) {
  let attempts = 0;
  return page.route((url) => url.pathname === editorPdfPath && !url.searchParams.has('inline'), (route) => {
    const request = route.request();
    const { pathname, search } = new URL(request.url());
    operations.push(`${request.method()} ${pathname}${search}`);
    attempts += 1;
    return respond(route, attempts);
  });
}

const pagesLine = (page) => page.getByTestId('doc-included-pages');

/**
 * Abrir el editor y esperar a que el formulario esté montado. El primer test
 * de la corrida paga la compilación en frío de la ruta, y sin este ancla el
 * assert de la línea de páginas se comía ese arranque.
 */
async function openEditor(page) {
  await page.goto('/panel/documents/1/edit');
  await expect(page.getByRole('textbox', { name: /^T[ií]tulo\s*\*?$/i }))
    .toHaveValue('Contrato de Servicios', { timeout: 60_000 });
}
const portadaToggle = (page) => page.getByTestId('doc-cover-portada').getByRole('switch');
const actionsTrigger = (page) => page.getByTestId('doc-document-actions-trigger');
const pendingProjectDialog = (page) => page.getByRole('dialog', { name: 'Proyecto sin guardar' });
const professionalOption = 'Descargar PDF · Profesional';
const originalOption = /^(Descargar PDF original|Download original PDF)$/;
const originalDocument = {
  ...mockDocument,
  content_format: 'pdf',
  content_markdown: '',
  pdf: { version: 1, filename: 'Documento original.pdf', text_status: 'indexed' },
};
const projectOptions = [
  { id: 41, name: 'Proyecto guardado' },
  { id: 42, name: 'Proyecto pendiente' },
];
const persistedProjectPdf = pdfFixture('Original saved project');
const updatedProjectPdf = pdfFixture('New saved project');
const originalPdf = pdfFixture('Original uploaded PDF');
const professionalRequest = `GET ${editorPdfPath}?template=professional`;
const downloadScenarios = [
  {
    label: 'Markdown',
    document: mockDocument,
    option: professionalOption,
    request: professionalRequest,
    storedPdf: persistedProjectPdf,
    savedPdf: updatedProjectPdf,
  },
  {
    label: 'the original PDF',
    document: originalDocument,
    option: originalOption,
    request: `GET ${editorPdfPath}`,
    storedPdf: originalPdf,
    savedPdf: originalPdf,
  },
];

async function selectPendingProject(page) {
  await page.getByTestId('doc-project-select').fill(projectOptions[1].name);
  await page.getByTestId('doc-project-select-option-42').click();
}

async function requestPdf(page, option = professionalOption) {
  await actionsTrigger(page).click();
  await page.getByRole('menuitem', { name: option, exact: true }).click();
}

async function expectFocusOnActions(page) {
  const trigger = actionsTrigger(page);
  await expect(pendingProjectDialog(page)).toHaveCount(0);
  await expect(trigger).toHaveAttribute('aria-expanded', 'false');
  await expect(page.getByTestId('doc-document-actions').locator('[role="menu"]')).toHaveCount(0);
  await expect(trigger).toBeEnabled();
  await expect(trigger).toBeFocused({ timeout: 4_000 });
}

async function prepareProjectDownload(page, { document = mockDocument, waitForPdf } = {}) {
  let saved = { ...document, project: projectOptions[0].id };
  const originalFile = document.content_format === 'pdf' ? originalPdf : null;
  const operations = [];
  const downloaded = [];
  page.on('download', (download) => downloaded.push(download));

  // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
  await mockApi(page, baseHandler(({ apiPath, method, route }) => {
    if (apiPath === 'accounting/projects/') return json({ results: projectOptions });
    if (apiPath === 'documents/1/detail/') return json(saved);
    if (apiPath === 'documents/1/pdf/' && originalFile) {
      return { status: 200, contentType: 'application/pdf', body: originalFile };
    }
    if (apiPath === 'documents/1/update/' && method === 'PATCH') {
      operations.push(`PATCH /api/${apiPath}`);
      saved = { ...saved, ...route.request().postDataJSON(), updated_at: '2026-08-18T11:00:00Z' };
      return json(saved);
    }
    return null;
  }));
  await routeEditorPdf(page, operations, async (route) => {
    await waitForPdf;
    const body = originalFile ?? (saved.project === projectOptions[1].id ? updatedProjectPdf : persistedProjectPdf);
    return route.fulfill({ status: 200, contentType: 'application/pdf', body });
  });
  await openEditor(page);
  await expect(page.getByTestId('doc-project-select')).toHaveValue(projectOptions[0].name);
  await selectPendingProject(page);
  return { operations, downloaded, getSavedDocument: () => saved };
}

async function setEditorTheme(page, theme) {
  const root = page.locator('html');
  const isDark = () => root.evaluate((html) => html.classList.contains('dark'));
  if (await isDark() !== (theme === 'dark')) {
    const label = theme === 'dark' ? 'Cambiar a modo oscuro' : 'Cambiar a modo claro';
    await page.getByRole('button', { name: label }).first().click();
  }
  await expect.poll(isDark).toBe(theme === 'dark');
}

function opaqueColorHex(color) {
  const channels = color.match(/^rgb\((\d+), (\d+), (\d+)\)$/)?.slice(1);
  if (!channels) throw new Error(`Expected an opaque computed color, received ${color}`);
  return `#${channels.map((channel) => Number(channel).toString(16).padStart(2, '0')).join('')}`;
}

test.describe('Admin Document — Descargar PDF', () => {
  test.setTimeout(90_000);

  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8700, role: 'admin', is_staff: true } });
  });

  // Sin esta línea, saber qué trae el archivo obligaba a descargarlo: es el
  // hueco por el que el defecto pasó desapercibido.
  test('the pages line drops the cover as soon as its checkbox goes off', {
    tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
    await mockApi(page, baseHandler());
    await openEditor(page);
    await expect(pagesLine(page)).toContainText('portada · subportada · contenido · contraportada');

    await portadaToggle(page).click();

    await expect(pagesLine(page)).toContainText('subportada · contenido · contraportada');
    await expect(pagesLine(page)).not.toContainText('portada · subportada');
  });

  for (const theme of ['light', 'dark']) {
    test(`fits the unsaved-project download actions in ${theme}`, {
      tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:display'],
    }, async ({ page }) => {
      // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
      await page.setViewportSize({ width: 784, height: 751 });
      await mockApi(page, baseHandler(({ apiPath }) => (
        apiPath === 'accounting/projects/'
          ? json({ results: projectOptions })
          : null
      )));
      await openEditor(page);
      await setEditorTheme(page, theme);
      await selectPendingProject(page);
      await requestPdf(page);

      const modal = page.getByRole('dialog', { name: 'Proyecto sin guardar' });
      const buttons = modal.getByTestId('base-modal-actions').getByRole('button');
      await expect(buttons).toHaveText(['Seguir editando', 'Descargar lo guardado', 'Guardar y descargar']);
      for (const [width, row] of [[1440, true], [784, true], [580, true], [520, false], [390, false], [320, false]]) {
        await page.setViewportSize({ width, height: 751 });
        await expect.poll(async () => {
          const [first, second, third] = await buttons.evaluateAll((elements) => elements.map((element) => {
            const { x, y, width } = element.getBoundingClientRect();
            return { x, y, width, fits: element.scrollWidth <= element.clientWidth };
          }));
          const sameRow = first.y === second.y && second.y === third.y && first.x < second.x && second.x < third.x;
          const sameColumn = first.x === second.x && second.x === third.x
            && first.width === second.width && second.width === third.width && first.y < second.y && second.y < third.y;
          return [first.fits && second.fits && third.fits, sameRow, sameColumn];
        }).toEqual([true, row, !row]);

        await buttons.nth(0).focus();
        await page.keyboard.press('Tab');
        await expect(buttons.nth(1)).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(buttons.nth(2)).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(buttons.nth(1)).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(buttons.nth(0)).toBeFocused();
      }

      await buttons.nth(0).click();
      await expect(page.getByTestId('doc-field-dirty-project')).toBeVisible();

      await page.getByTestId('doc-unsaved-notice').getByRole('button', { name: 'Descartar cambios' }).click();
      const standardFooter = page.getByRole('dialog').getByTestId('base-modal-actions');
      await expect(standardFooter.getByRole('button')).toHaveCount(2);
      await expect(standardFooter).toHaveCSS('flex-direction', 'column-reverse');
      const confirm = standardFooter.getByTestId('confirm-modal-confirm');
      await expect(confirm).toHaveClass(/\bbg-danger-strong\b/);
    });

    test(`PA-328 distinguishes the save action from the footer in ${theme}`, {
      tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:display'],
    }, async ({ page }) => {
      // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
      await page.setViewportSize({ width: 784, height: 751 });
      await mockApi(page, baseHandler(({ apiPath }) => (
        apiPath === 'accounting/projects/' ? json({ results: projectOptions }) : null
      )));
      await openEditor(page);
      await setEditorTheme(page, theme);
      await selectPendingProject(page);
      await requestPdf(page);
      const primary = pendingProjectDialog(page).getByRole('button', { name: 'Guardar y descargar' });
      await page.mouse.move(0, 0);

      for (const width of [390, 784, 1440]) {
        await page.setViewportSize({ width, height: 850 });
        const labelRatio = await textContrast(primary);
        const colors = await primary.evaluate((button) => {
          const buttonStyle = getComputedStyle(button);
          const footer = button.closest('[data-testid="base-modal-actions"]');
          return {
            foreground: buttonStyle.color,
            fill: buttonStyle.backgroundColor,
            border: buttonStyle.borderTopColor,
            footer: getComputedStyle(footer).backgroundColor,
          };
        });
        const sample = `${theme}/${width}: ${JSON.stringify(colors)}`;

        expect.soft(labelRatio, sample).toBeGreaterThanOrEqual(4.5);
        expect.soft(contrastRatio(opaqueColorHex(colors.fill), opaqueColorHex(colors.footer)), sample)
          .toBeGreaterThanOrEqual(3);
      }
    });
  }

  for (const scenario of downloadScenarios) {
    for (const dismissal of ['Escape', 'Seguir editando']) {
      test(`PA-328 returns focus after ${dismissal} for ${scenario.label}`, {
        tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:failure'],
      }, async ({ page }) => {
        // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
        const { operations, downloaded } = await prepareProjectDownload(page, { document: scenario.document });
        if (dismissal === 'Escape') {
          await actionsTrigger(page).press('Enter');
          await page.keyboard.press('End');
          await page.keyboard.press('Enter');
          await expect(pendingProjectDialog(page)).toBeVisible();
          await page.keyboard.press('Escape');
        } else {
          await requestPdf(page, scenario.option);
          await pendingProjectDialog(page).getByRole('button', { name: dismissal }).click();
        }

        await expect(page.getByTestId('doc-field-dirty-project')).toBeVisible();
        expect(operations).toEqual([]);
        expect(downloaded).toHaveLength(0);
        await expectFocusOnActions(page);
      });
    }

    test(`PA-328 returns focus after downloading the stored version for ${scenario.label}`, {
      tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:success'],
    }, async ({ page }) => {
      // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
      const { operations, downloaded, getSavedDocument } = await prepareProjectDownload(page, { document: scenario.document });
      await requestPdf(page, scenario.option);
      const downloadPromise = page.waitForEvent('download');
      await pendingProjectDialog(page).getByRole('button', { name: 'Descargar lo guardado' }).click();

      const download = await downloadPromise;
      expect(await readFile(await download.path())).toEqual(scenario.storedPdf);
      expect(operations).toEqual([scenario.request]);
      expect(getSavedDocument().project).toBe(projectOptions[0].id);
      expect(downloaded).toHaveLength(1);
      await expect(page.getByTestId('doc-field-dirty-project')).toBeVisible();
      await expectFocusOnActions(page);
    });

    test(`PA-328 resumes tabbing from Actions after saving and downloading ${scenario.label}`, {
      tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:success'],
    }, async ({ page }) => {
      // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
      const { operations, downloaded, getSavedDocument } = await prepareProjectDownload(page, { document: scenario.document });
      await requestPdf(page, scenario.option);
      const downloadPromise = page.waitForEvent('download');
      await pendingProjectDialog(page).getByRole('button', { name: 'Guardar y descargar' }).click();

      const download = await downloadPromise;
      expect(await readFile(await download.path())).toEqual(scenario.savedPdf);
      expect(operations).toEqual(['PATCH /api/documents/1/update/', scenario.request]);
      expect(getSavedDocument().project).toBe(projectOptions[1].id);
      expect(downloaded).toHaveLength(1);
      await expect(page.getByTestId('doc-unsaved-notice')).toBeHidden();
      await expectFocusOnActions(page);
      await page.keyboard.press('Tab');
      await expect(page.getByTestId('doc-cancel')).toBeFocused();
    });
  }

  test('PA-328 preserves focus chosen during a delayed download', {
    tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const { promise, resolve } = Promise.withResolvers();
    // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
    await prepareProjectDownload(page, { waitForPdf: promise });
    await requestPdf(page);
    const title = page.getByRole('textbox', { name: /^T[ií]tulo\s*\*?$/i });
    const downloadPromise = page.waitForEvent('download');

    try {
      await pendingProjectDialog(page).getByRole('button', { name: 'Descargar lo guardado' }).click();
      await expect(pendingProjectDialog(page)).toHaveCount(0);
      await expect(actionsTrigger(page)).toHaveText('Descargando…');
      await title.click();
      await expect(title).toBeFocused();
    } finally {
      resolve();
    }

    await downloadPromise;
    await expect(actionsTrigger(page)).toHaveText('Acciones');
    await expect(title).toBeFocused();
  });

  for (const [template, label, storedTemplate] of [
    ['professional', 'Profesional', 'friendly'],
    ['friendly', 'Amigable', 'professional'],
  ]) {
    const storedDocument = { ...mockDocument, template_style: storedTemplate };
    const menuItem = `Descargar PDF · ${label}`;
    const pdfRequest = `GET ${editorPdfPath}?template=${template}`;

    test(`recovers the ${template} PDF download after saving the pending covers`, {
      tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:success'],
    }, async ({ page }) => {
      const operations = [];
      const downloaded = [];
      const pdf = pdfFixture(`Saved ${template} document without cover`);
      let saved = storedDocument;
      page.on('download', (download) => downloaded.push(download));
      // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
      await mockApi(page, baseHandler(({ apiPath, method, route }) => {
        if (apiPath === 'documents/1/update/' && method === 'PATCH') {
          operations.push('PATCH');
          saved = { ...saved, ...route.request().postDataJSON(), updated_at: '2026-08-18T11:00:00Z' };
          return json(saved);
        }
        return null;
      }, storedDocument));
      await routeEditorPdf(page, operations, (route, attempt) => {
        if (attempt === 1) return route.abort('connectionclosed');
        return route.fulfill({ status: 200, contentType: 'application/pdf', body: pdf });
      });
      await openEditor(page);
      await portadaToggle(page).click();

      await page.getByTestId('doc-document-actions-trigger').click();
      await page.getByRole('menuitem', { name: menuItem, exact: true }).click();
      const downloadPromise = page.waitForEvent('download');
      await page.getByTestId('confirm-modal-confirm').click();

      const download = await downloadPromise;
      expect(await readFile(await download.path())).toEqual(pdf);
      expect(download.suggestedFilename()).toBe('Contrato de Servicios.pdf');
      await expect(page.getByTestId('doc-document-actions-trigger')).toBeEnabled();
      await expect(page.getByTestId('doc-unsaved-notice')).toBeHidden();
      expect(saved.include_portada).toBe(false);
      expect(operations).toEqual(['PATCH', pdfRequest, pdfRequest]);
      expect(downloaded).toHaveLength(1);
    });

    test(`shows a failure after a second interrupted ${template} PDF response`, {
      tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:failure'],
    }, async ({ page }) => {
      const operations = [];
      const downloaded = [];
      page.on('download', (download) => downloaded.push(download));
      // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
      await mockApi(page, baseHandler(({ apiPath, method }) => {
        if (apiPath === 'documents/1/update/' && method === 'PATCH') {
          operations.push('PATCH');
          return json(storedDocument);
        }
        return null;
      }, storedDocument));
      await routeEditorPdf(page, operations, (route) => route.abort('connectionclosed'));
      await openEditor(page);

      await page.getByTestId('doc-document-actions-trigger').click();
      await page.getByRole('menuitem', { name: menuItem, exact: true }).click();

      await expect(page.getByText('No se pudo descargar el PDF', { exact: true }).first()).toBeVisible();
      await expect(page.getByTestId('doc-document-actions-trigger')).toBeEnabled();
      expect(operations).toEqual([pdfRequest, pdfRequest]);
      expect(downloaded).toHaveLength(0);
    });
  }

  test('choosing the stored version downloads without saving the pending covers', {
    tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const pdfCalls = [];
    let patchCalled = false;
    // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
    await mockApi(page, baseHandler(async (ctx) => {
      if (ctx.apiPath === 'documents/1/update/' && ctx.method === 'PATCH') {
        patchCalled = true;
        return json(mockDocument);
      }
      return pdfStub(pdfCalls)(ctx);
    }));
    await openEditor(page);
    await portadaToggle(page).click();

    await page.getByTestId('doc-document-actions-trigger').click();
    await page.getByRole('menuitem', { name: 'Descargar PDF · Profesional', exact: true }).click();
    await page.getByTestId('confirm-modal-secondary').click();

    expect(patchCalled).toBe(false);
    expect(pdfCalls).toHaveLength(1);
    // Lo pendiente sigue pendiente: se descargó lo guardado a sabiendas.
    await expect(page.getByTestId('doc-unsaved-notice')).toBeVisible();
  });

  test('keeping the editing cancels the download instead of building a stale file', {
    tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    const pdfCalls = [];
    // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
    await mockApi(page, baseHandler(pdfStub(pdfCalls)));
    await openEditor(page);
    await portadaToggle(page).click();

    await page.getByTestId('doc-document-actions-trigger').click();
    await page.getByRole('menuitem', { name: 'Descargar PDF · Profesional', exact: true }).click();
    await page.getByRole('button', { name: 'Seguir editando' }).click();

    expect(pdfCalls).toEqual([]);
    await expect(pagesLine(page)).toContainText('subportada · contenido · contraportada');
  });

  test('a clean form downloads straight away, con el estilo elegido', {
    tag: [...ADMIN_DOCUMENT_PDF_DOWNLOAD, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const pdfCalls = [];
    // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
    await mockApi(page, baseHandler(pdfStub(pdfCalls)));
    await openEditor(page);
    await expect(pagesLine(page)).toContainText('portada');

    await page.getByTestId('doc-document-actions-trigger').click();
    await page.getByRole('menuitem', { name: 'Descargar PDF · Amigable', exact: true }).click();

    await expect.poll(() => pdfCalls.length).toBe(1);
    expect(pdfCalls[0]).toContain('template=friendly');
  });

  test('the PDF preview shows the generated file for the saved configuration', {
    tag: [...ADMIN_DOCUMENT_PDF_PREVIEW, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    const pdfCalls = [];
    // quality: allow-deep-link (el editor se alcanza por URL en todo el spec)
    await mockApi(page, baseHandler(pdfStub(pdfCalls)));
    await openEditor(page);

    await page.getByTestId('doc-preview-pdf').click();

    await expect(page.getByTestId('doc-pdf-preview-pages'))
      .toContainText('portada · subportada · contenido · contraportada');
    await expect(page.getByTestId('doc-pdf-preview-frame')).toBeVisible();
    expect(pdfCalls[0]).toContain('inline=1');
  });
});
