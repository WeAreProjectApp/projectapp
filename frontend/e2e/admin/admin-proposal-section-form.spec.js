/**
 * E2E tests for admin proposal section editing via FORM mode.
 *
 * Covers: editing each major section type using structured form fields,
 * verifying the save payload contains correct content_json structure,
 * and that data persists correctly via the API.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { selectProposalDestination } from '../helpers/proposal-navigation.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { VIEWPORTS } from '../helpers/viewports.js';
import {
  ADMIN_PROPOSAL_SECTION_EDIT_FORM,
} from '../helpers/flow-tags.js';

const PROPOSAL_ID = 1;
const userId = 7100;

function _buildSection(id, type, title, order, contentJson = {}) {
  return {
    id,
    section_type: type,
    title,
    order,
    is_enabled: true,
    is_wide_panel: type === 'functional_requirements',
    content_json: contentJson,
  };
}

const mockProposal = {
  id: PROPOSAL_ID,
  uuid: '11111111-1111-1111-1111-111111111111',
  title: 'E2E Section Form Test',
  client_name: 'Form Client',
  client_email: 'form@test.com',
  language: 'es',
  status: 'draft',
  total_investment: '5000000',
  currency: 'COP',
  view_count: 0,
  sent_at: null,
  expires_at: null,
  sections: [
    _buildSection(101, 'greeting', 'Greeting', 0, { clientName: '', inspirationalQuote: '' }),
    _buildSection(102, 'executive_summary', '🧾 Resumen ejecutivo', 1, {
      index: '1', title: 'Resumen ejecutivo', paragraphs: [], highlightsTitle: 'Incluye', highlights: [],
    }),
    _buildSection(103, 'context_diagnostic', '🧩 Contexto', 2, {
      index: '2', title: 'Contexto', paragraphs: [], issuesTitle: 'Desafíos', issues: [],
      opportunityTitle: 'Oportunidad', opportunity: '',
    }),
    _buildSection(104, 'conversion_strategy', 'Enfoque largo Acacia QA', 3, {
      index: '3', title: 'Estrategia', intro: '', steps: [], resultTitle: '', result: '',
    }),
    _buildSection(105, 'design_ux', '🎨 Diseño UX', 4, {
      index: '4', title: 'Diseño UX', paragraphs: [], focusTitle: '', focusItems: [],
      objectiveTitle: '', objective: '',
    }),
    _buildSection(106, 'creative_support', '🤝 Acompañamiento', 5, {
      index: '5', title: 'Acompañamiento', paragraphs: [], includesTitle: '', includes: [], closing: '',
    }),
    _buildSection(107, 'development_stages', '📌 Etapas', 6, { stages: [] }),
    _buildSection(108, 'functional_requirements', '🧩 Requerimientos', 7, {
      index: '7', title: 'Requerimientos', intro: '',
      groups: [{ id: 'views', icon: '🖥️', title: 'Vistas', description: '', items: [] }],
      additionalModules: [],
    }),
    _buildSection(109, 'timeline', '⏳ Cronograma', 8, {
      index: '8', title: 'Cronograma', introText: '', totalDuration: '', phases: [],
    }),
    _buildSection(110, 'investment', '💰 Inversión', 9, {
      index: '9', title: 'Inversión', introText: '', totalInvestment: '', currency: 'COP',
      whatsIncluded: [], paymentOptions: [], paymentMethods: [], valueReasons: [],
    }),
    _buildSection(111, 'final_note', '📝 Nota Final', 10, {
      index: '10', title: 'Nota Final', message: '', personalNote: '', teamName: '', teamRole: '',
      contactEmail: '', commitmentBadges: [], validityMessage: '', thankYouMessage: '',
    }),
    _buildSection(112, 'next_steps', '✅ Próximos pasos', 11, {
      index: '11', title: 'Próximos pasos', introMessage: '', steps: [], ctaMessage: '',
      primaryCTA: { text: '', link: '' }, secondaryCTA: { text: '', link: '' },
      contactMethods: [], validityMessage: '', thankYouMessage: '',
    }),
  ],
  requirement_groups: [],
};

function buildMockHandler(capturedUpdates, updateResponse) {
  return async ({ route, apiPath }) => {
    if (apiPath === 'auth/check/') {
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ user: { username: 'admin', is_staff: true } }),
      };
    }
    if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(mockProposal),
      };
    }
    const sectionMatch = apiPath.match(/^proposals\/sections\/(\d+)\/update\/$/);
    if (sectionMatch) {
      const sectionId = parseInt(sectionMatch[1]);
      const body = route.request().postDataJSON();
      if (capturedUpdates) {
        capturedUpdates.push({ sectionId, body });
      }
      const section = mockProposal.sections.find(s => s.id === sectionId);
      const override = await updateResponse?.(section, body);
      if (override) return override;

      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...section, ...body, content_json: body.content_json || section?.content_json || {} }),
      };
    }
    return null;
  };
}

/**
 * Helper: navigate to edit page, switch to Secciones tab, expand a section,
 * and return the section editor container.
 */
async function openSectionEditor(page, capturedUpdates, sectionType, updateResponse) {
  await mockApi(page, buildMockHandler(capturedUpdates, updateResponse));
  await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });

  // Switch to Secciones tab
  await selectProposalDestination(page, 'proposal', 'sections');

  // Find section header and expand it
  await page.getByTestId(`section-header-${sectionType}`).click();

  await page.getByTestId('section-editor').waitFor({ state: 'visible' });
}

async function fillEditorialList(editor, label, values, listIndex) {
  await editor.getByRole('textbox', { name: `${label} 1`, exact: true }).fill(values[0]);
  await editor.getByRole('button', { name: 'Añadir elemento', exact: true }).nth(listIndex).click();
  await editor.getByRole('textbox', { name: `${label} 2`, exact: true }).fill(values[1]);
}

const sectionFooterViewports = [
  { name: 'C04 mobile', size: { width: 390, height: 844 } },
  { name: 'C04 tablet', size: { width: 784, height: 1024 } },
  { name: 'compact', size: VIEWPORTS.compact },
  { name: 'portrait', size: VIEWPORTS.portrait },
  { name: 'desktop', size: VIEWPORTS.desktop },
];

const jsonTabSequences = [
  {
    name: 'closed',
    async startsIn(editor) {
      return [
        editor.getByRole('textbox', { name: 'Resultado esperado', exact: true }),
        editor.getByRole('button', { name: 'Mostrar JSON crudo' }),
      ];
    },
  },
  {
    name: 'open',
    async startsIn(editor) {
      await editor.getByRole('button', { name: 'Mostrar JSON crudo' }).click();
      return [editor.locator('textarea[readonly]')];
    },
  },
];

async function expectVisibleKeyboardFocus(page, destination) {
  await expect(destination.and(page.locator(':focus-visible'))).toBeFocused();
}

async function expectSectionTabOrder(page, stops) {
  await stops[0].focus();
  await expect(stops[0]).toBeFocused();
  for (const stop of stops.slice(1)) {
    await page.keyboard.press('Tab');
    await expectVisibleKeyboardFocus(page, stop);
  }
  for (const stop of stops.slice(0, -1).reverse()) {
    await page.keyboard.press('Shift+Tab');
    await expectVisibleKeyboardFocus(page, stop);
  }
}

async function expectReadableSectionFooter(page, actions) {
  const title = actions.getByText('Enfoque largo Acacia QA', { exact: true });
  await expect(title).toBeInViewport({ ratio: 1 });
  await expect(actions.getByRole('button', { name: 'Guardar Sección' })).toBeInViewport({ ratio: 1 });
  await expect(actions.getByRole('button', { name: 'Previsualizar' })).toBeInViewport({ ratio: 1 });
  const wordLineCounts = await title.evaluate((element) => {
    const text = element.firstChild;
    return Array.from(text.textContent.matchAll(/\S+/g), (word) => {
      const range = document.createRange();
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      return range.getClientRects().length;
    });
  });
  expect(wordLineCounts).toEqual([1, 1, 1, 1]);
  const proposalPreview = page.getByRole('link', { name: 'Previsualizar propuesta' });
  await expect.poll(async () => {
    const sectionBox = await actions.boundingBox();
    const proposalBox = await proposalPreview.boundingBox();
    return sectionBox.y + sectionBox.height <= proposalBox.y;
  }).toBe(true);
}

test.describe('Proposal Section Edit — Form Mode', () => {
  test.setTimeout(60_000);
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: userId, role: 'admin', is_staff: true },
    });
  });

  test('keeps the section actions inside the mobile viewport while editing', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    await page.setViewportSize(VIEWPORTS.compact);
    await openSectionEditor(page, [], 'investment');

    const actions = page.getByTestId('proposal-section-actions');
    const editor = page.getByTestId('section-editor');
    await expect(actions).toHaveAttribute('data-section-id', '110');
    await expect(actions.getByRole('button', { name: 'Guardar Sección' })).toBeInViewport();

    await editor.getByRole('button', { name: 'Mostrar JSON crudo' }).click();
    await expect(editor.getByRole('button', { name: 'Ocultar JSON crudo' })).toBeFocused();
    const lastField = editor.locator('textarea[readonly]');
    await lastField.focus();
    await expect(lastField).toBeFocused();
    await expect(actions.getByRole('button', { name: 'Previsualizar' })).toBeInViewport();
    const lastBox = await lastField.boundingBox();
    const actionBox = await actions.boundingBox();
    expect(lastBox.y + lastBox.height).toBeLessThan(actionBox.y);

    const preview = actions.getByRole('button', { name: 'Previsualizar' });
    await preview.click();
    const closePreview = page.getByRole('button', { name: 'Cerrar vista previa' });
    await expect(closePreview).toBeVisible();
    await closePreview.click();
    await expect(preview).toBeFocused();
  });

  // PA-376 catches tab stops from other sections appearing before the active footer.
  for (const viewport of sectionFooterViewports) {
    for (const json of jsonTabSequences) {
      test('keeps native section tab order with JSON ' + json.name + ' on ' + viewport.name, {
        tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@outcome:success', '@role:admin'],
      }, async ({ page }) => {
        await page.setViewportSize(viewport.size);
        await openSectionEditor(page, [], 'conversion_strategy');
        const editor = page.getByTestId('section-editor');
        const actions = page.getByTestId('proposal-section-actions');
        await expect(actions).toHaveAttribute('data-section-id', '104');
        await expectSectionTabOrder(page, [
          ...await json.startsIn(editor),
          actions.getByRole('button', { name: 'Guardar Sección' }),
          actions.getByRole('button', { name: 'Previsualizar' }),
          page.getByTestId('section-header-design_ux').getByRole('button', { name: '🎨 Diseño UX' }),
        ]);
      });
    }

    // The old flex row squeezed the label between the buttons inside a narrow Panel.
    test('keeps the active section footer readable on ' + viewport.name, {
      tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@outcome:success', '@role:admin'],
    }, async ({ page }) => {
      await page.setViewportSize(viewport.size);
      await openSectionEditor(page, [], 'conversion_strategy');
      const editor = page.getByTestId('section-editor');
      const actions = page.getByTestId('proposal-section-actions');

      await expectReadableSectionFooter(page, actions);

      await editor.getByRole('button', { name: 'Mostrar JSON crudo' }).click();
      const lastField = editor.locator('textarea[readonly]');
      await lastField.focus();
      await expect(lastField).toBeFocused();
      await expect(lastField).toBeInViewport({ ratio: 1 });
      await expectReadableSectionFooter(page, actions);
      await expect.poll(async () => {
        const field = await lastField.boundingBox();
        const footer = await actions.boundingBox();
        return field.y + field.height < footer.y;
      }).toBe(true);
    });
  }

  test('returns focus to the active section preview after switching sections', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@outcome:success', '@role:admin'],
  }, async ({ page }) => {
    await page.setViewportSize(VIEWPORTS.compact);
    await openSectionEditor(page, [], 'conversion_strategy');
    const editors = page.getByTestId('section-editor');
    const draft = editors.first().getByRole('textbox', { name: 'Resultado esperado' });
    await draft.fill('Borrador de Enfoque');
    await page.getByTestId('section-header-design_ux').click();
    await expect(editors).toHaveCount(2);
    const activeEditor = editors.last();
    const actions = page.getByTestId('proposal-section-actions');
    await expect(actions).toHaveAttribute('data-section-id', '105');

    const toggle = activeEditor.getByRole('button', { name: 'Mostrar JSON crudo' });
    const save = actions.getByRole('button', { name: 'Guardar Sección' });
    const preview = actions.getByRole('button', { name: 'Previsualizar' });
    await toggle.focus();
    await page.keyboard.press('Tab');
    await expectVisibleKeyboardFocus(page, save);
    await page.keyboard.press('Tab');
    await expectVisibleKeyboardFocus(page, preview);
    await page.keyboard.press('Enter');
    const close = page.getByRole('button', { name: 'Cerrar vista previa' });
    await expectVisibleKeyboardFocus(page, close);
    await page.keyboard.press('Enter');
    await expectVisibleKeyboardFocus(page, preview);
    await page.keyboard.press('Shift+Tab');
    await expectVisibleKeyboardFocus(page, save);
    await expect(draft).toHaveText('Borrador de Enfoque');
  });

  test('retries the active section after an unavailable save', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@outcome:failure', '@role:admin'],
  }, async ({ page }) => {
    const updates = [];
    const updateResponse = () => updates.length === 1
      ? { status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Servicio no disponible' }) }
      : null;
    await openSectionEditor(page, updates, 'conversion_strategy', updateResponse);
    const editor = page.getByTestId('section-editor');
    const field = editor.getByRole('textbox', { name: 'Resultado esperado' });
    const actions = page.getByTestId('proposal-section-actions');
    const save = actions.getByRole('button', { name: 'Guardar Sección' });
    const matchesUpdate = (response) => (
      response.request().method() === 'PATCH' && response.url().endsWith('/proposals/sections/104/update/')
    );

    await field.fill('Borrador recuperable');
    const [failure] = await Promise.all([page.waitForResponse(matchesUpdate), save.click()]);
    expect(failure.status()).toBe(503);
    await expect(field).toHaveText('Borrador recuperable');
    await expect(actions).toHaveAttribute('data-section-id', '104');

    const [retry] = await Promise.all([page.waitForResponse(matchesUpdate), save.click()]);
    expect(retry.status()).toBe(200);
    await expect(editor).toHaveCount(0);
    expect(updates.map(({ sectionId }) => sectionId)).toEqual([104, 104]);
    expect(updates[1].body).toEqual(updates[0].body);
    expect(updates[1].body.content_json.result).toBe('Borrador recuperable');
  });

  test('preserves the active draft when another section finishes saving', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const updates = [];
    let finishSave;
    const waitingForSave = new Promise((resolve) => { finishSave = resolve; });
    const investment = mockProposal.sections.find(s => s.id === 110);
    await openSectionEditor(page, updates, 'greeting', async (section, body) => {
      await waitingForSave;
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          section: { ...section, ...body },
          investment_section: { ...investment, title: 'Inversión guardada en el servidor' },
        }),
      };
    });

    const actions = page.getByTestId('proposal-section-actions');
    await actions.getByRole('button', { name: 'Guardar Sección' }).click();
    await expect(actions.getByRole('button', { name: 'Guardando...' })).toBeDisabled();

    await page.getByTestId('section-header-investment').click();
    const title = page.getByTestId('section-editor').last().getByRole('textbox', { name: 'Título de la sección' });
    await title.fill('Mi borrador de inversión');
    await expect(actions).toHaveAttribute('data-section-id', '110');

    finishSave();
    await expect(page.getByTestId('section-editor')).toHaveCount(1);
    await expect(title).toHaveValue('Mi borrador de inversión');
    await expect(title).toBeFocused();
    await expect(actions).toHaveAttribute('data-section-id', '110');
    expect(updates.map(update => update.sectionId)).toEqual([101]);
  });

  test('loads proposal edit page with sections tab showing all 12 sections', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    await mockApi(page, buildMockHandler(null));
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);

    // Switch to sections tab
    await selectProposalDestination(page, 'proposal', 'sections');

    // Verify all section titles are visible
    await expect(page.getByText('Greeting', { exact: true })).toBeVisible();
    await expect(page.getByText('🧾 Resumen ejecutivo')).toBeVisible();
    await expect(page.getByText('🧩 Contexto')).toBeVisible();
  });

  test('greeting: fills clientName and inspirationalQuote, saves correct payload', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'greeting');

    // Fill greeting fields — find the section editor area
    const editor = page.getByTestId('section-editor');

    await editor.getByLabel('Nombre del cliente').fill('María García');
    await editor.getByRole('textbox', { name: 'Frase inspiracional', exact: true }).fill('Design is how it works.');

    // Click save
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    // Verify captured payload
    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.sectionId).toBe(101);
    expect(last.body.content_json.clientName).toBe('María García');
    expect(last.body.content_json.inspirationalQuote).toBe('Design is how it works\\.');
    expect(last.body.content_json.text_formats['/inspirationalQuote']).toBe('markdown_html_v1');
    expect(last.body.content_json._editMode).toBe('form');
  });

  test('executive_summary: fills paragraphs and highlights, saves arrays', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'executive_summary');

    const editor = page.getByTestId('section-editor');

    await fillEditorialList(editor, 'Párrafos', ['Primer párrafo.', 'Segundo párrafo.'], 0);
    await fillEditorialList(editor, 'Highlights / Incluye', ['Diseño personalizado', 'Desarrollo responsivo'], 1);

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.body.content_json._editMode).toBe('form');
    expect(last.body.content_json.paragraphs).toEqual(['<p>Primer párrafo.</p>&#10;', '<p>Segundo párrafo.</p>&#10;']);
    expect(last.body.content_json.highlights).toEqual(['<p>Diseño personalizado</p>&#10;', '<p>Desarrollo responsivo</p>&#10;']);
    expect(last.body.content_json.text_formats).toEqual({
      '/paragraphs/0': 'markdown_html_v1', '/paragraphs/1': 'markdown_html_v1',
      '/highlights/0': 'markdown_html_v1', '/highlights/1': 'markdown_html_v1',
    });
  });

  test('context_diagnostic: fills issues and opportunity, saves correctly', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'context_diagnostic');

    const editor = page.getByTestId('section-editor');

    await editor.getByRole('textbox', { name: 'Párrafos 1', exact: true }).fill('Contexto del proyecto.');
    await fillEditorialList(editor, 'Problemas', ['Falta de web', 'Sin presencia digital'], 1);
    await editor.getByRole('textbox', { name: 'Oportunidad', exact: true }).fill('Crear plataforma de confianza.');

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.body.content_json.paragraphs).toEqual(['<p>Contexto del proyecto.</p>&#10;']);
    expect(last.body.content_json.issues).toEqual(['<p>Falta de web</p>&#10;', '<p>Sin presencia digital</p>&#10;']);
    expect(last.body.content_json.opportunity).toBe('Crear plataforma de confianza\\.');
  });

  test('save button auto-collapses the section editor on success', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    await openSectionEditor(page, [], 'greeting');

    const editor = page.getByTestId('section-editor');
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();

    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);
  });

  test('save failure keeps the editor open and shows an error notification', {
    tag: ['@outcome:error', ...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const baseHandler = buildMockHandler(null);
    await mockApi(page, (ctx) => {
      if (/^proposals\/sections\/\d+\/update\/$/.test(ctx.apiPath)) {
        return {
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ error: 'La sección no pudo guardarse.' }),
        };
      }
      return baseHandler(ctx);
    });
    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);
    await selectProposalDestination(page, 'proposal', 'sections');
    await page.getByTestId('section-header-greeting').click();
    const editor = page.getByTestId('section-editor');
    await editor.waitFor({ state: 'visible' });

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();

    // The failure surfaces as a panel notification and the editor stays open.
    await expect(page.getByText('La sección no pudo guardarse.')).toBeVisible();
    await expect(editor).toBeVisible();
  });

  test('section title change is included in save payload', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'greeting');

    const editor = page.getByTestId('section-editor');

    await editor.getByLabel('Título de la sección').fill('Custom Greeting Title');

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.body.title).toBe('Custom Greeting Title');
  });

  test('greeting with empty fields saves empty strings', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'greeting');

    const editor = page.getByTestId('section-editor');

    // Leave all fields empty, just click save
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.body.content_json._editMode).toBe('form');
    expect(last.body.content_json).not.toHaveProperty('rawText');
  });

  test('executive_summary with empty textareas saves empty arrays', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'executive_summary');

    const editor = page.getByTestId('section-editor');
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.body.content_json.paragraphs).toEqual([]);
    expect(last.body.content_json.highlights).toEqual([]);
  });

  test('investment: save blocked when optional module has no price', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    // Build a proposal with an investment section that has an optional module without price
    const proposalWithInvestment = JSON.parse(JSON.stringify(mockProposal));
    proposalWithInvestment.sections[9].content_json = {
      index: '9', title: 'Inversión', introText: '', totalInvestment: '5000000', currency: 'COP',
      modules: [
        { id: 'mod1', name: 'Módulo Base', price: 3000000, included: true, is_required: true },
        { id: 'mod2', name: 'Módulo Premium', price: 0, included: true, is_required: false },
      ],
      whatsIncluded: [], paymentOptions: [], paymentMethods: [], valueReasons: [],
    };

    const captured = [];
    await mockApi(page, async ({ route, apiPath }) => {
      if (apiPath === 'auth/check/') return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return { status: 200, contentType: 'application/json', body: JSON.stringify(proposalWithInvestment) };
      const sectionMatch = apiPath.match(/^proposals\/sections\/(\d+)\/update\/$/);
      if (sectionMatch) {
        captured.push({ sectionId: parseInt(sectionMatch[1]), body: route.request().postDataJSON() });
        const section = proposalWithInvestment.sections.find(s => s.id === parseInt(sectionMatch[1]));
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...section }) };
      }
      return null;
    });

    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);
    await selectProposalDestination(page, 'proposal', 'sections');

    await page.getByTestId('section-header-investment').click();
    await page.getByTestId('section-editor').waitFor({ state: 'visible' });

    const editor = page.getByTestId('section-editor');
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();

    // Save should be blocked — validation error shown
    const validation = page.getByRole('alert').filter({ hasText: 'No se puede guardar' });
    await expect(validation).toContainText('Módulo Premium');

    // No API call should have been made
    expect(captured.length).toBe(0);
  });

  test('commercial_conditions: the section editor owns the texts and hands the pricing back untouched', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const proposalWithConditions = JSON.parse(JSON.stringify(mockProposal));
    proposalWithConditions.sections.push(_buildSection(113, 'commercial_conditions', '📋 Condiciones comerciales', 12, {
      index: '12', title: 'Condiciones comerciales', packagesTitle: 'Paquetes de requerimientos',
      packagesIntro: '', hourlyRate: 30000, currency: 'COP',
      hourPackagesMode: 'manual', manualHourlyRate: 45000, manualCurrency: 'COP',
      manualPackageRates: [{ packageId: 7, hourlyRate: 52000 }],
      packages: [{ id: 7, name: 'Ágil', hours: 20, discountPercent: 10, note: '', hourlyRate: 35000 }],
      effortBadge: '', scopeTitle: 'Alcance', scopeParagraphs: ['p1'],
    }));

    const captured = [];
    await mockApi(page, async ({ route, apiPath }) => {
      if (apiPath === 'auth/check/') return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return { status: 200, contentType: 'application/json', body: JSON.stringify(proposalWithConditions) };
      const sectionMatch = apiPath.match(/^proposals\/sections\/(\d+)\/update\/$/);
      if (sectionMatch) {
        captured.push({ sectionId: parseInt(sectionMatch[1]), body: route.request().postDataJSON() });
        const section = proposalWithConditions.sections.find(s => s.id === parseInt(sectionMatch[1]));
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...section }) };
      }
      return null;
    });

    await page.goto(`/es-co/panel/proposals/${PROPOSAL_ID}/edit`);
    await selectProposalDestination(page, 'proposal', 'sections');

    await page.getByTestId('section-header-commercial_conditions').click();
    await page.getByTestId('section-editor').waitFor({ state: 'visible' });
    const editor = page.getByTestId('section-editor');

    // The per-section form is a lazily-loaded chunk, so wait for a field that
    // must be present before asserting other fields are absent — otherwise the
    // toHaveCount(0) checks below can pass simply because the form has not
    // rendered yet, and the fill() that follows races the chunk.
    await expect(editor.getByLabel('Título de los paquetes')).toBeVisible();

    // Rates and packages moved to the «Paquetes de requerimientos» tab; this editor only
    // points at them.
    await expect(editor.getByTestId('hour-rate-tab-hint')).toContainText('Paquetes de requerimientos');
    await expect(editor.getByTestId('hour-packages-mode-manual')).toHaveCount(0);
    await expect(editor.getByTestId('apply-base-rate-all')).toHaveCount(0);
    await expect(editor.getByLabel('Tarifa base por hora')).toHaveCount(0);

    await editor.getByLabel('Título de los paquetes').fill('Paquetes editados');
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    await expect(editor).toHaveCount(0);

    // Saving the texts must not disturb the pricing this form no longer edits.
    expect(captured).toHaveLength(1);
    const cj = captured[0].body.content_json;
    expect(cj.packagesTitle).toBe('Paquetes editados');
    expect(cj.hourPackagesMode).toBe('manual');
    expect(cj.manualHourlyRate).toBe(45000);
    expect(cj.manualCurrency).toBe('COP');
    expect(cj.manualPackageRates).toEqual([{ packageId: 7, hourlyRate: 52000 }]);
    expect(cj.packages[0]).toMatchObject({ id: 7, name: 'Ágil', hours: 20, hourlyRate: 35000 });
    expect(cj._editMode).toBe('form');
  });

  test('form mode payload never includes rawText', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'context_diagnostic');

    const editor = page.getByTestId('section-editor');
    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.body.content_json._editMode).toBe('form');
    expect(last.body.content_json).not.toHaveProperty('rawText');
  });

  test('conversion_strategy: fills intro and result, saves correct payload', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'conversion_strategy');

    const editor = page.getByTestId('section-editor');

    await editor.getByRole('textbox', { name: 'Introducción', exact: true }).fill('Nuestra estrategia digital.', { timeout: 5000 });
    await editor.getByRole('textbox', { name: 'Resultado esperado', exact: true }).fill('Incremento del 30% en conversiones.', { timeout: 5000 });

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click({ timeout: 5000 });
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.sectionId).toBe(104);
    expect(last.body.content_json.intro).toBe('Nuestra estrategia digital\\.');
    expect(last.body.content_json.result).toBe('Incremento del 30\\% en conversiones\\.');
    expect(last.body.content_json._editMode).toBe('form');
  });

  test('timeline: fills introText and totalDuration, saves correct payload', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'timeline');

    const editor = page.getByTestId('section-editor');

    await editor.getByRole('textbox', { name: 'Texto introductorio', exact: true }).fill('Fases del proyecto.');
    await editor.getByLabel('Duración total').fill('3 meses');

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click();
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.sectionId).toBe(109);
    expect(last.body.content_json.introText).toBe('Fases del proyecto\\.');
    expect(last.body.content_json.totalDuration).toBe('3 meses');
    expect(last.body.content_json._editMode).toBe('form');
  });

  test('investment: fills introText and totalInvestment, saves correct payload', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'investment');

    const editor = page.getByTestId('section-editor');

    await editor.getByRole('textbox', { name: 'Texto introductorio', exact: true }).fill('Tu inversión incluye todo el desarrollo.', { timeout: 5000 });
    // Note: totalInvestment is displayed as read-only info box in the investment section editor
    // (editable only from the General tab), so we only fill introText here.

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click({ timeout: 5000 });
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.sectionId).toBe(110);
    expect(last.body.content_json.introText).toBe('Tu inversión incluye todo el desarrollo\\.');
    expect(last.body.content_json._editMode).toBe('form');
  });

  test('design_ux: fills paragraphs and focusItems, saves correct payload', {
    tag: [...ADMIN_PROPOSAL_SECTION_EDIT_FORM, '@role:admin'],
  }, async ({ page }) => {
    const captured = [];
    await openSectionEditor(page, captured, 'design_ux');

    const editor = page.getByTestId('section-editor');

    await editor.getByRole('textbox', { name: 'Párrafos 1', exact: true }).fill('Diseño centrado en el usuario.', { timeout: 5000 });
    await fillEditorialList(editor, 'Items de enfoque', ['Usabilidad', 'Accesibilidad'], 1);

    await page.getByTestId('proposal-section-actions').getByRole('button', { name: 'Guardar Sección' }).click({ timeout: 5000 });
    // After successful save, the parent auto-collapses the section editor
    await expect(editor).toHaveCount(0);

    expect(captured.length).toBeGreaterThanOrEqual(1);
    const last = captured[captured.length - 1];
    expect(last.sectionId).toBe(105);
    expect(last.body.content_json.paragraphs).toEqual(['<p>Diseño centrado en el usuario.</p>&#10;']);
    expect(last.body.content_json.focusItems).toEqual(['<p>Usabilidad</p>&#10;', '<p>Accesibilidad</p>&#10;']);
    expect(last.body.content_json._editMode).toBe('form');
  });
});
