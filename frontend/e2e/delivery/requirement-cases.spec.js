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

async function openDiscovery(page, request, testInfo) {
  const data = await fixture(request, testInfo, 'discovery-private')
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
