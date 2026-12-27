/**
 * The team writes the cases of a discovery in the panel, over the real API and a disposable database.
 * The other checks of this page simulate the server, so none of them notices what it refuses.
 *
 * @flow:admin-proposal-requirements-discovery
 */
import { test, expect } from '../helpers/test.js'
import { ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY } from '../helpers/flow-tags.js'
import { waitForNuxtApp } from '../helpers/navigation.js'
import { selectProposalDestination } from '../helpers/proposal-navigation.js'
import { authenticatePanel, fixture, frontendUrl } from './helpers.js'

const BY_PLACE = 'MÓDULO 1 · Catálogo, por el lugar donde está'

async function openDiscovery(page, request, testInfo, mode = 'discovery-private') {
  const data = await fixture(request, testInfo, mode)
  await authenticatePanel(page, data)
  await page.goto(`${frontendUrl}/es-co/panel/proposals/${data.discovery.first}/edit`, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await selectProposalDestination(page, 'proposal', 'requirements-discovery')
  await expect(page.getByTestId('requirement-outline')).toBeVisible()
  return code => page.locator(`[data-node="roles/lector"] [data-requirement="${data.discovery.first}-${code}"]`)
}

const editor = page => page.getByTestId('requirement-case-editor')

async function save(page) {
  await editor(page).getByTestId('requirement-case-save').click()
  await expect(editor(page)).toHaveCount(0)
}

async function writeModule(page, code, module) {
  await page.getByRole('button', { name: `Editar ${code}`, exact: true }).click()
  await editor(page).getByText('Sólo para el equipo').click()
  await editor(page).getByTestId('requirement-case-module').fill(module)
  await save(page)
}

/** The document as it is saved now, the way the team copies it. */
async function documentOf(page) {
  await page.getByTestId('proposal-discovery-document').click()
  await page.getByTestId('proposal-discovery-show-source').click()
  return page.getByTestId('proposal-discovery-source').textContent()
}

/** Sends another document and stops where it says what would change. */
async function review(page, text) {
  await page.getByRole('button', { name: 'Reemplazar con un documento' }).click()
  const dialog = page.getByTestId('requirement-document-replace')
  await dialog.getByRole('textbox', { name: /^Documento/ }).fill(text)
  await dialog.getByRole('button', { name: 'Ver qué cambia' }).click()
  return dialog
}

test('a new requirement takes the module of the title above it', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
  const requirement = await openDiscovery(page, request, testInfo)
  await page.getByRole('button', { name: 'Nuevo caso en Lector' }).click()
  await editor(page).getByLabel('Título').fill('Renovar un préstamo')
  await editor(page).getByRole('textbox', { name: 'Paso 1', exact: true }).fill('El lector pulsa «Renovar».')
  await editor(page).getByLabel('Resultado esperado').fill('Aparece la nueva fecha.')
  await save(page)
  await expect(requirement('REQ-005').getByTestId('requirement-expected')).toContainText('Aparece la nueva fecha.')
  await expect(requirement('REQ-005').getByTestId('requirement-internal')).toContainText(BY_PLACE)
})

test('a requirement goes back to the module of its place when its own is emptied', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
  const requirement = await openDiscovery(page, request, testInfo)
  await requirement('REQ-002').getByTestId('requirement-toggle').click()
  await writeModule(page, 'REQ-002', 'Reservas')
  await expect(requirement('REQ-002').getByTestId('requirement-internal')).toContainText('MóduloReservas')
  await writeModule(page, 'REQ-002', '')
  await expect(requirement('REQ-002').getByTestId('requirement-internal')).toContainText(BY_PLACE)
})

// Llegó a salir como un solo texto corrido: los títulos iguales a un párrafo, y los pasos sin su número.
test('the view of the document keeps its titles and the number of each step', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the proposal editor is the entry point; the discovery is reached through its navigation)
  await openDiscovery(page, request, testInfo)
  await page.getByTestId('proposal-discovery-document').click()
  const view = page.getByTestId('proposal-discovery-rendered')
  await expect(view.getByRole('heading', { name: /Reservar un libro prestado/ })).toHaveCSS('font-weight', '700')
  await expect(view.locator('ol').first()).toHaveCSS('list-style-type', 'decimal')
  // Each part is apart: the expected result was read as the end of the last step.
  await expect(view.getByRole('listitem').filter({ hasText: 'Resultado esperado' })).toHaveCount(0)
})

// ── Lo que el cliente ya ve ──

// El aviso llega antes de guardar, y dice a quién le llega. Seguir editando no guarda nada.
test('a change of a delivered requirement says that the client reads it', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const requirement = await openDiscovery(page, request, testInfo, 'discovery-delivered')
  await requirement('REQ-002').getByTestId('requirement-toggle').click()
  await page.getByRole('button', { name: 'Editar REQ-002', exact: true }).click()
  await editor(page).getByLabel('Resultado esperado').fill('La reserva dura tres días.')
  await editor(page).getByTestId('requirement-case-save').click()
  const reach = editor(page).getByTestId('requirement-reach')
  await expect(reach).toContainText('Este cambio llega a la entrega «Catálogo y préstamos». El cliente verá lo nuevo en REQ-002, en revisión.')
  await reach.getByRole('button', { name: 'Guardar y mostrarlo' }).click()
  await expect(editor(page)).toHaveCount(0)
  await expect(requirement('REQ-002').getByTestId('requirement-expected')).toContainText('La reserva dura tres días.')
})

// Lo aprobado sólo se reemplaza con otra versión y su nota, y vuelve a revisión.
test('an approved requirement goes back to review with another version', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const requirement = await openDiscovery(page, request, testInfo, 'discovery-answered')
  await requirement('REQ-001').getByTestId('requirement-toggle').click()
  await expect(requirement('REQ-001').getByTestId('requirement-locked')).toContainText('Lo aprobó Nora Díaz')
  await expect(page.getByRole('button', { name: /^(Editar|Retirar) REQ-001$/ })).toHaveCount(0)
  await page.getByRole('button', { name: 'Nueva versión de REQ-001' }).click()
  await editor(page).getByLabel('Por qué cambia').fill('La biblioteca agregó un piso.')
  await editor(page).getByLabel('Resultado esperado').fill('Aparece el libro con su piso, su sala y su estante.')
  await editor(page).getByRole('button', { name: 'Ver qué va a pasar' }).click()
  await expect(editor(page).getByTestId('requirement-reach')).toContainText('En revisión')
  await editor(page).getByRole('button', { name: 'Crear la versión nueva' }).click()
  await expect(editor(page)).toHaveCount(0)
  await expect(requirement('REQ-001').getByTestId('requirement-state')).toContainText('En revisión')
  await page.getByRole('button', { name: 'Versiones de REQ-001' }).click()
  const versions = page.getByTestId('requirement-versions')
  await expect(versions.getByTestId('requirement-version-2')).toContainText('Por qué cambió: La biblioteca agregó un piso.')
  await expect(versions.getByTestId('requirement-version-1')).toContainText('La aprobó Nora Díaz')
})

// La nota está arriba del formulario y el botón abajo: si no la lleva hasta ella, parece que no hace nada.
test('another version without its note takes the team to write it', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  const requirement = await openDiscovery(page, request, testInfo, 'discovery-answered')
  await requirement('REQ-001').getByTestId('requirement-toggle').click()
  await page.getByRole('button', { name: 'Nueva versión de REQ-001' }).click()
  await editor(page).getByLabel('Resultado esperado').fill('Aparece el libro con su piso, su sala y su estante.')
  await editor(page).getByRole('button', { name: 'Ver qué va a pasar' }).click()
  await expect(editor(page).getByLabel('Por qué cambia')).toBeFocused()
  await expect(editor(page).getByText('Escribe por qué cambia.')).toBeInViewport()
  await expect(editor(page).getByTestId('requirement-reach')).toHaveCount(0)
})

// Un documento entero tampoco pasa por encima de lo aprobado: se dice cuál es, y no se guarda nada.
test('a document that touches an approved requirement is stopped before saving', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  await openDiscovery(page, request, testInfo, 'discovery-answered')
  const text = await documentOf(page)
  const dialog = await review(page, text.replace('Buscar un libro', 'Encontrar un libro').replace('Prestar un ejemplar', 'Prestar un libro'))
  await expect(dialog.getByTestId('requirement-document-changes')).toContainText('El cliente ya aprobó REQ-001.')
  await expect(dialog.getByTestId('requirement-document-changes').getByRole('listitem')).toContainText(['REQ-001 · Encontrar un libro: el título', 'REQ-003 · Prestar un libro: el título'])
  await expect(dialog.getByTestId('requirement-document-save')).toHaveCount(0)
})

// El documento de antes todavía trae un caso que se retiró: el cliente lo leería otra vez en cuanto se guarde.
test('a document that brings a requirement back says who is going to read it', {
  tag: [...ADMIN_PROPOSAL_REQUIREMENTS_DISCOVERY, '@role:admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const requirement = await openDiscovery(page, request, testInfo, 'discovery-delivered')
  const text = await documentOf(page)
  await page.getByTestId('proposal-discovery-outline').click()
  await requirement('REQ-002').getByTestId('requirement-toggle').click()
  await page.getByRole('button', { name: 'Retirar REQ-002' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Retirar', exact: true }).click()
  await expect(requirement('REQ-002')).toHaveCount(0)

  await page.getByTestId('proposal-discovery-document').click()
  const dialog = await review(page, text)
  await expect(dialog.getByRole('heading', { level: 3 })).toHaveText(['Vuelven · 1'])
  await dialog.getByTestId('requirement-document-save').click()
  await expect(dialog.getByTestId('requirement-reach')).toContainText('Vuelve REQ-002, en revisión: el cliente lo verá al guardar.')
  await dialog.getByTestId('requirement-reach-confirm').click()
  await expect(dialog).toHaveCount(0)
})
