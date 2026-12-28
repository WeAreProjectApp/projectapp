/** The team delivers a discovery and follows what the client answers, over the real API, JWT and a disposable database. */
import { test, expect } from '../helpers/test.js'
import { waitForNuxtApp } from '../helpers/navigation.js'
import { PLATFORM_DELIVERY_FROM_DISCOVERY } from '../helpers/flow-tags.js'
import { authenticate, backendUrl, fixture, frontendUrl } from './helpers.js'

test.setTimeout(60_000)

async function openDeliveries(page, request, testInfo, mode) {
  const data = await fixture(request, testInfo, mode)
  await authenticate(page, request, data, 'admin')
  await page.goto(`${frontendUrl}/es-co/platform/projects`, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await page.getByTestId(`project-row-${data.project.id}`).or(page.getByTestId(`project-card-${data.project.id}`)).click()
  await page.getByRole('link', { name: 'Entregas', exact: true }).click()
  await expect(page.getByTestId('delivery-stages')).toBeVisible()
  return data
}

/** What the client would find right now. */
async function clientReading(request, data) {
  const session = await (await request.post(`${backendUrl}/api/accounts/login/`, { data: data.client })).json()
  const response = await request.get(`${backendUrl}/api/accounts/projects/${data.project.id}/delivery/discovery/`, {
    headers: { Authorization: `Bearer ${session.tokens.access}` },
  })
  return response.json()
}

async function prepare(page, phase) {
  await page.getByTestId('delivery-prepare').click()
  await page.getByLabel('Fase', { exact: false }).selectOption({ label: phase })
  await page.getByTestId('delivery-prepare-confirm').click()
  await expect(page.getByTestId('delivery-prepare-form')).toHaveCount(0)
}

const publishButton = page => page.getByRole('button', { name: 'Publicar para revisión' })

// Preparar no le muestra nada al cliente. Publicar dice antes cuánto va a recibir.
test('the team delivers a phase of the discovery', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await openDeliveries(page, request, testInfo, 'discovery-private')
  await expect(page.getByTestId('delivery-undelivered')).toHaveText('Hay 6 casos sin entregar.')
  await prepare(page, 'Catálogo y préstamos · 4')
  await expect(page.getByTestId('delivery-undelivered')).toHaveText('Hay 2 casos sin entregar.')
  expect((await clientReading(request, data)).count).toBe(0)

  await publishButton(page).click()
  await expect(page.getByTestId('delivery-reach').getByRole('listitem')).toHaveText(['4 casos', '16 datos de prueba', '2 contraseñas'])
  await page.getByTestId('delivery-confirm-action').click()
  await expect(page.getByTestId('delivery-confirm-action')).toHaveCount(0)
  await expect(page.getByTestId('delivery-progress-text')).toHaveText('Ninguno aprobado · 4 los prueba el cliente')
  expect((await clientReading(request, data)).requirements.map(row => row.id)).toEqual(['REQ-001', 'REQ-002', 'REQ-003', 'REQ-004'])
})

// Los otros dos rótulos de la tarjeta que salían en inglés: el estado y la fase.
test('the team reads the state and the phase in the language of the requirements', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the address in the other language is the behaviour under test)
  const data = await openDeliveries(page, request, testInfo, 'discovery-private')
  await prepare(page, 'Catálogo y préstamos · 4')
  // Only one phase is left, so nobody asks which.
  await page.getByTestId('delivery-prepare').click()
  await expect(page.getByTestId('delivery-undelivered')).toHaveCount(0)

  await page.goto(`${frontendUrl}/en-us/platform/projects/${data.project.id}/delivery`, { waitUntil: 'domcontentloaded' })
  await expect(page).toHaveURL(`${frontendUrl}/es-co/platform/projects/${data.project.id}/delivery`)
  await page.getByTestId('requirement-open-all').click()
  const first = page.locator(`[data-requirement="${data.discovery.first}-REQ-001"]`)
  await expect(first).toContainText('Sin publicar')
  await expect(first).toContainText('Fase 1')
})

// Un grupo entero sale del borrador de una vez, y queda por entregar.
test('the team leaves a group out of the delivery', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  await openDeliveries(page, request, testInfo, 'discovery-private')
  await prepare(page, 'Catálogo y préstamos · 4')
  await page.getByRole('button', { name: /^Bibliotecario/ }).click()
  await page.getByRole('button', { name: 'Quitar de esta entrega los 2 casos sin publicar de este grupo' }).last().click()
  await expect(page.getByTestId('delivery-undelivered')).toHaveText('Hay 4 casos sin entregar.')
  await expect(page.getByTestId('requirement-count')).toHaveText('2 casos')
})

// Un caso sin pasos no se puede probar: se nombra, y nada se publica.
test('an unfinished requirement stops the publication by its name', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  const data = await openDeliveries(page, request, testInfo, 'discovery-private')
  await prepare(page, 'Renovaciones e inventario · 2')
  await publishButton(page).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('alert')).toContainText('Antes, completa estos casos en el levantamiento')
  await expect(dialog).toContainText('REQ-001: los pasos')
  await expect(page.getByTestId('delivery-confirm-action')).toBeDisabled()
  expect((await clientReading(request, data)).count).toBe(0)
})

test('the team replies to a comment inside its requirement', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await openDeliveries(page, request, testInfo, 'discovery-answered')
  await expect(page.getByTestId('delivery-progress-text')).toHaveText('1 aprobado · 2 los prueba el cliente · 1 por corregir')
  await page.getByTestId('delivery-next-case').click()
  const row = page.locator(`[data-requirement="${data.discovery.first}-REQ-003"]`)
  await expect(row.getByTestId('delivery-case-answer')).toContainText('La fecha de devolución no sale en el recibo.')
  await row.getByRole('button', { name: 'Responder' }).click()
  await row.getByTestId('delivery-case-reply-text').fill('Ya sale en el recibo.')
  await row.getByTestId('delivery-case-reply-send').click()
  await expect(row.getByTestId('delivery-case-message')).toContainText(['Gracias.', 'Ya sale en el recibo.'])
})

// La nota interna sólo la lee el equipo, sin salir de la entrega.
test('the team reads why a requirement changed', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  await openDeliveries(page, request, testInfo, 'discovery-answered')
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('vence')
  await page.getByRole('button', { name: 'Versiones de REQ-004' }).click()
  const history = page.getByTestId('requirement-versions')
  await expect(history.getByTestId('requirement-version-2')).toContainText('Por qué cambió: La biblioteca pidió avisar con más tiempo.')
  await expect(history.getByTestId('requirement-version-2')).toContainText('Qué cambió: la descripción y los pasos')
  await expect(history.getByTestId('requirement-version-1')).toContainText('La aprobó Nora Díaz')
})

// Lo aprobado no se corrige desde la entrega: el enlace lleva al caso en el levantamiento.
test('an approved requirement only offers another version', {
  tag: [...PLATFORM_DELIVERY_FROM_DISCOVERY, '@role:platform-admin', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await openDeliveries(page, request, testInfo, 'discovery-answered')
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('LIB-0101')
  const row = page.locator(`[data-requirement="${data.discovery.first}-REQ-001"]`)
  await expect(row.getByTestId('delivery-case-locked')).toContainText('Está aprobado: no se puede cambiar.')
  await expect(row.getByRole('link', { name: 'Crear una versión nueva en el levantamiento' })).toHaveAttribute('href',
    `/es-co/panel/proposals/${data.discovery.first}/edit?tab=proposal&section=requirements-discovery&caso=${data.discovery.first}-REQ-001`)
})
