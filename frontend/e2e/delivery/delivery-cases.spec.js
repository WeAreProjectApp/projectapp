/** The client tests what was delivered and answers each case in its place, over the real API, JWT and a disposable database. */
import { test, expect } from '../helpers/test.js'
import { waitForNuxtApp } from '../helpers/navigation.js'
import { PLATFORM_DELIVERY_CASES, PLATFORM_LEGACY_ROUTE_REDIRECTS } from '../helpers/flow-tags.js'
import { copyButtonsBeside } from '../helpers/requirement-outline.js'
import { textContrast } from '../helpers/text-contrast.js'
import { authenticate, backendUrl, fixture, frontendUrl } from './helpers.js'

test.setTimeout(60_000)

async function openProject(page, data) {
  await page.goto(`${frontendUrl}/es-co/platform/projects`, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await page.getByTestId(`project-row-${data.project.id}`).or(page.getByTestId(`project-card-${data.project.id}`)).click()
  await expect(page.getByRole('link', { name: 'Entregas', exact: true })).toBeVisible()
}

async function openDeliveries(page, data) {
  await openProject(page, data)
  await page.getByRole('link', { name: 'Entregas', exact: true }).click()
  await expect(page.getByTestId('requirement-outline')).toBeVisible()
}

async function start(page, request, testInfo, mode = 'discovery-delivered') {
  const data = await fixture(request, testInfo, mode)
  await authenticate(page, request, data)
  await openDeliveries(page, data)
  return data
}

const PHONE = { width: 390, height: 844 }
const address = (data, req = '', section = 'delivery') => `${frontendUrl}/es-co/platform/projects/${data.project.id}/${section}${req && `?caso=${data.discovery.first}-${req}`}`
const place = (page, key) => page.locator(`[data-node="${key}"]`)
/** Only the group of the next case is open, so whoever wants another one opens it. */
async function openGroup(page, key) {
  const toggle = place(page, key).getByTestId('requirement-node-toggle')
  if (await toggle.getAttribute('aria-expanded') === 'false') await toggle.click()
  return place(page, key)
}
/** The only place that shows a case whole. In the others there is a reference to it. */
const caseAt = (page, data, req) => page.locator(`[data-requirement="${data.discovery.first}-${req}"]`)
const progress = page => page.getByTestId('delivery-progress-text')
/** Whether nothing covers a title, not even the bars that stay on top. */
const uncovered = title => title.evaluate((button) => {
  const { left, top } = button.getBoundingClientRect()
  return button.contains(document.elementFromPoint(left + 24, top + 4))
})
/** Appi stays still while the page moves below it, so nothing that is read or pressed may reach its edge. */
const underAppi = page => page.evaluate(() => {
  const edge = document.querySelector('[data-testid="appi-launcher"]').getBoundingClientRect().left
  const area = document.querySelector('[data-testid="delivery-cases"]')
  const texts = document.createTreeWalker(area, NodeFilter.SHOW_TEXT)
  const found = [...area.querySelectorAll('button, a, input, select, textarea')].filter(control => control.getBoundingClientRect().right > edge).map(control => control.outerHTML.slice(0, 120))
  while (texts.nextNode()) {
    // What only a screen reader says takes no room.
    if (texts.currentNode.parentElement.closest('.sr-only')) continue
    const range = document.createRange()
    range.selectNodeContents(texts.currentNode)
    if ([...range.getClientRects()].some(({ width, right }) => width && right > edge)) found.push(texts.currentNode.textContent.trim())
  }
  return found.filter(Boolean)
})
/** Reads the clipboard like a person does: by pasting it. */
async function pasted(page) {
  const search = page.getByRole('searchbox', { name: 'Buscar' })
  await search.fill('')
  await search.press('ControlOrMeta+V')
  return search.inputValue()
}

/** What the team writes in the discovery while she reads, once it has confirmed that it reaches her. */
async function teamWrites(request, data, code, change) {
  const panel = `${backendUrl}/api/proposals/${data.discovery.first}/requirements-discovery/`
  const headers = { Cookie: `sessionid=${data.panel_session}; csrftoken=${data.csrf_token}`, 'X-CSRFToken': data.csrf_token }
  const outline = await (await request.get(`${panel}outline/`, { headers })).json()
  const changes = [{ code, if_match: outline.requirements.find(row => row.id === code).etag, ...change }]
  const write = extra => request.post(`${panel}cases/`, { headers, data: { request_id: `change-${extra.confirm ? 2 : 1}`, changes, ...extra } })
  const asked = await write({})
  expect(asked.status()).toBe(409)
  expect((await write({ confirm: true, preview_hash: (await asked.json()).preview_hash })).ok()).toBeTruthy()
}

// El resumen es lo primero que ve: desde ahí tiene que saber que le toca algo.
test('the summary of the project says what waits and takes her there', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the summary)
  const data = await fixture(request, testInfo, 'discovery-answered')
  await authenticate(page, request, data)
  await openProject(page, data)
  const waiting = page.getByTestId('project-cases-to-test')
  await expect(waiting).toContainText('Tienes 2 casos por probar.')
  await waiting.getByRole('link', { name: 'Ir a Entregas' }).click()
  await expect(progress(page)).toHaveText('1 aprobado · 2 por probar · 1 lo corrige el equipo')
})

// Cada caso se lee igual: qué es, quién lo hace, los pasos, el resultado esperado y con qué probarlo.
test('client opens the next requirement and reads how to test it', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo)
  await expect(progress(page)).toHaveText('Ninguno aprobado · 4 por probar')
  await expect(page.getByTestId('requirement-general-data')).toContainText('https://pruebas.example.test')
  await page.getByTestId('delivery-next-case').click()
  await expect(caseAt(page, data, 'REQ-001').getByTestId('requirement-toggle')).toBeFocused()
  await caseAt(page, data, 'REQ-002').getByTestId('requirement-toggle').click()
  const row = caseAt(page, data, 'REQ-002')
  await expect(row.locator('h5, h6')).toHaveText([/Reservar un libro prestado/, 'Descripción', 'Pasos', 'Resultado esperado', 'Datos para este caso', /Sólo para este caso/, /También te sirven/])
  await expect(row.locator('ol > li')).toHaveCount(3)
  await expect(page.getByTestId('requirement-outline')).not.toContainText(/Soporte interno|Nota interna|Consultar el inventario/)
})

test('a requirement of two places is whole only once', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo)
  const librarian = await openGroup(page, 'roles/bibliotecario')
  await librarian.locator('[data-reference]').getByRole('button', { name: /Reservar un libro prestado/ }).click()
  await expect(caseAt(page, data, 'REQ-002').getByTestId('requirement-toggle')).toBeFocused()
  await expect(caseAt(page, data, 'REQ-002')).toContainText('Recibe un aviso cuando vuelve.')
  await page.getByTestId('requirement-open-all').click()
  await expect(page.getByTestId('requirement-body')).toHaveCount(4)
})

// La cuenta está escrita una sola vez, en su grupo. El caso que la usa la trae entera y dice de dónde viene.
test('a requirement brings the account it is tested with', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo)
  await openGroup(page, 'roles/bibliotecario')
  await caseAt(page, data, 'REQ-003').getByTestId('requirement-toggle').click()
  const account = caseAt(page, data, 'REQ-003').getByTestId('requirement-used-data')
  await expect(account.getByRole('heading')).toContainText('De Bibliotecario')
  await expect(account).toContainText('Sirve para sus 2 casos.')
  await expect(account.locator('code')).toHaveText('nora.diaz@example.test')
  await expect(account).toContainText('********')
  await expect(account.getByRole('button', { name: 'Copiar contraseña' })).toBeVisible()
})

test('client approves a requirement and goes on with the next one', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await start(page, request, testInfo)
  await page.getByTestId('delivery-next-case').click()
  const first = caseAt(page, data, 'REQ-001')
  await first.getByRole('radio', { name: /^Aprobar/ }).check()
  await first.getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(first.getByTestId('delivery-answer-result')).toBeFocused()
  await expect(progress(page)).toHaveText('1 aprobado · 3 por probar')
  await first.getByRole('button', { name: 'Siguiente caso' }).click()
  await expect(caseAt(page, data, 'REQ-002').getByTestId('requirement-toggle')).toBeFocused()
  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(progress(page)).toHaveText('1 aprobado · 3 por probar')
})

test('a rejection explains itself before it is saved', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  const data = await start(page, request, testInfo)
  await page.getByTestId('delivery-next-case').click()
  const first = caseAt(page, data, 'REQ-001')
  await first.getByRole('radio', { name: /^Rechazar/ }).check()
  await first.getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(first.getByTestId('delivery-answer-why')).toBeFocused()
  await expect(first).toContainText('Escribe por qué, para que el equipo lo pueda corregir.')
  await first.getByTestId('delivery-answer-why').fill('No aparece el estante.')
  await first.getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(first.getByTestId('delivery-answer-result')).toContainText('No aparece el estante.')
  await expect(first.getByTestId('requirement-state')).toContainText('lo corrige el equipo')
})

// El equipo corrige el caso mientras ella lo tiene abierto. Nunca responde por un texto que no leyó.
test('an answer about an old text brings the new one and keeps the words', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  const data = await start(page, request, testInfo)
  await page.getByTestId('delivery-next-case').click()
  const first = caseAt(page, data, 'REQ-001')
  await first.getByRole('radio', { name: /^Con observaciones/ }).check()
  await first.getByTestId('delivery-answer-why').fill('No dice en qué sala está.')
  await teamWrites(request, data, 'REQ-001', { mode: 'update', expected_result: 'Aparece el libro con su piso, su sala y su estante.' })

  await first.getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(first.getByTestId('requirement-expected')).toContainText('Aparece el libro con su piso')
  await expect(first.getByTestId('delivery-answer-changed')).toContainText('El equipo cambió este caso mientras lo leías.')
  await first.getByRole('radio', { name: /^Con observaciones/ }).check()
  await expect(first.getByTestId('delivery-answer-why')).toHaveValue('No dice en qué sala está.')
  await first.getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(first.getByTestId('requirement-state')).toContainText('Con observaciones')
})

// Dejó dos pestañas abiertas. Aprobar es definitivo, así que se le dice y la página se pone al día.
test('an answer to what she approved in another tab says so', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
}, async ({ page, request, context }, testInfo) => {
  const data = await start(page, request, testInfo)
  await page.getByTestId('delivery-next-case').click()
  const [first, tab] = [caseAt(page, data, 'REQ-001'), await context.newPage()]
  await tab.goto(address(data, 'REQ-001'), { waitUntil: 'domcontentloaded' })
  await expect(caseAt(tab, data, 'REQ-001')).toContainText('Funciona como dice arriba. Queda cerrado.')
  await caseAt(tab, data, 'REQ-001').getByRole('radio', { name: /^Aprobar/ }).check()
  await caseAt(tab, data, 'REQ-001').getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(progress(tab)).toHaveText('1 aprobado · 3 por probar')
  await tab.close()

  await first.getByRole('radio', { name: /^Con observaciones/ }).check()
  await first.getByTestId('delivery-answer-why').fill('No dice en qué sala está.')
  await first.getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(first.getByTestId('delivery-answer-result')).toBeFocused()
  await expect(first.getByTestId('delivery-answer-result')).toContainText('Ya lo habías aprobado.')
  await expect(progress(page)).toHaveText('1 aprobado · 3 por probar')
})

// Lo aprobado que se reemplaza vuelve a revisión, dice qué cambió y deja leer lo que ella aprobó.
test('another version of an approved requirement says what changed', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo, 'discovery-answered')
  await expect(progress(page)).toHaveText('1 aprobado · 2 por probar · 1 lo corrige el equipo')
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('vence')
  const row = caseAt(page, data, 'REQ-004')
  await expect(row.getByTestId('requirement-state')).toContainText('te toca probarlo')
  const news = row.getByTestId('requirement-news')
  await expect(news).toContainText('Qué cambió: la descripción y los pasos')
  // The note of the team never comes here.
  await expect(row).not.toContainText('La biblioteca pidió avisar con más tiempo.')
  await news.getByRole('button', { name: 'Ver lo que aprobaste' }).click()
  await expect(news.getByRole('article')).toContainText('No es lo que tienes que probar ahora.')
  await expect(news).toContainText('El sistema recuerda la devolución dos días antes.')
})

test('client reads what the team answered to her comments', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo, 'discovery-answered')
  await openGroup(page, 'roles/bibliotecario')
  const row = caseAt(page, data, 'REQ-003')
  await row.getByTestId('requirement-toggle').click()
  await expect(row.locator('blockquote')).toContainText(['La fecha de devolución no sale en el recibo.', 'Gracias. Ya la estamos agregando al recibo.'])
  await expect(row.getByRole('radio')).toHaveCount(0)
})

// Si no lo encontrara ahí, no sabría por qué se lo piden otra vez ni en qué fijarse.
test('a requirement that comes back says what she said and what the team answered', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo, 'discovery-returned')
  await openGroup(page, 'roles/bibliotecario')
  const row = caseAt(page, data, 'REQ-003')
  await row.getByTestId('requirement-toggle').click()
  const said = row.getByRole('region', { name: 'Lo que dijiste la última vez' })
  await expect(said.locator('blockquote')).toContainText(['La fecha de devolución no sale en el recibo.', 'Gracias. Ya la estamos agregando al recibo.'])
  await expect(row.getByRole('radio')).toHaveCount(3)
})

test('client reads what the team wrote in a requirement that waits for her', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  const data = await start(page, request, testInfo, 'discovery-returned')
  await openGroup(page, 'roles/lector')
  const row = caseAt(page, data, 'REQ-002')
  await row.getByTestId('requirement-toggle').click()
  await expect(row.getByRole('region', { name: 'El equipo te escribió' })).toContainText('La reserva ya manda el correo. Pruébala con la cuenta de Ana.')
})

test('client copies the email apart from its covered password', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request, context }, testInfo) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: frontendUrl })
  const data = await start(page, request, testInfo)
  const account = place(page, 'roles/lector').getByTestId('requirement-test-data').first()
  await account.getByRole('button', { name: 'Copiar correo' }).click()
  await expect(account.getByRole('status')).toHaveText('Copiado')
  expect(await pasted(page)).toBe('ana.ruiz@example.test')
  await account.getByRole('button', { name: 'Copiar contraseña' }).click()
  // Its own button says it: the notice of the email can still be there.
  await expect(account.getByTestId('requirement-copy-password')).toHaveAccessibleName('Copiado')
  await expect(account.getByTestId('requirement-password-covered')).toContainText('********')
  expect(await pasted(page)).toBe(data.discovery.password)
})

test('client uncovers a password with the eye', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await start(page, request, testInfo)
  const account = place(page, 'roles/lector').getByTestId('requirement-test-data').first()
  await expect(account).not.toContainText(data.discovery.password)
  await account.getByRole('button', { name: 'Ver contraseña' }).click()
  await expect(account.getByTestId('requirement-password')).toHaveText(data.discovery.password)
  await account.getByRole('button', { name: 'Ocultar contraseña' }).click()
  await expect(account).not.toContainText(data.discovery.password)
})

test('client finds a requirement by its test data', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  await start(page, request, testInfo)
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('sara.valentina')
  await expect(page.getByTestId('requirement-count')).toHaveText('1 caso')
  await expect(page.getByTestId('requirement-body')).toContainText('Trabajo del colegio')
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('')
  await expect(page.getByTestId('requirement-count')).toHaveText('4 casos')
  await expect(page.getByTestId('requirement-body')).toHaveCount(0)
})

// Un enlace compartido sirve también a quien todavía no ha iniciado sesión.
test('a shared link opens its requirement after signing in', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the behaviour under test)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await page.goto(address(data, 'REQ-003'), { waitUntil: 'domcontentloaded' })
  await page.getByLabel('Email').fill(data.client.email)
  await page.getByLabel(/Contraseña|Password/).first().fill(data.client.password)
  await page.keyboard.press('Enter')
  const row = caseAt(page, data, 'REQ-003')
  await expect(row.getByTestId('requirement-body')).toContainText('El préstamo queda registrado')
  await expect(row.getByTestId('requirement-toggle')).toBeFocused()
})

const inEnglish = url => url.replace('/es-co/', '/en-us/')

// Un caso tiene un solo texto, el que ella aprueba. En la dirección en inglés salía entre rótulos en inglés.
test('a link in the other language opens the requirement in the one it is written in', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the behaviour under test)
  // quality: allow-no-interaction (what matters is where the address arrives)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticate(page, request, data)
  // Whether a case is drawn under the address in English, even for an instant.
  await page.addInitScript(() => {
    globalThis.mixed = false
    new MutationObserver(() => { globalThis.mixed ||= location.pathname.startsWith('/en-us/') && Boolean(document.querySelector('[data-requirement]')) }).observe(document, { childList: true, subtree: true })
  })
  await page.goto(`${frontendUrl}/es-co/platform/projects`, { waitUntil: 'domcontentloaded' })
  await page.goto(inEnglish(address(data, 'REQ-002')), { waitUntil: 'domcontentloaded' })
  const row = caseAt(page, data, 'REQ-002')
  await expect(row.getByTestId('requirement-toggle')).toBeFocused()
  await expect(page).toHaveURL(address(data, 'REQ-002'))
  for (const label of ['Descripción', 'Quién lo hace', 'Pasos']) await expect(row).toContainText(label)
  expect(await page.evaluate(() => globalThis.mixed)).toBe(false)

  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(row).toContainText('Quién lo hace')
  await expect(page).toHaveURL(address(data, 'REQ-002'))
  // Going back leaves the deliveries. If the address in English had stayed behind, it would bring her here again.
  await page.goBack({ waitUntil: 'domcontentloaded' })
  await expect(page).toHaveURL(`${frontendUrl}/es-co/platform/projects`)
})

test('a requirement written in English is read whole in English', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the behaviour under test)
  // quality: allow-no-interaction (what matters is where the address arrives)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticate(page, request, data)
  // The library of the tests is in Spanish: here the server says that its proposal is in English.
  await page.route('**/delivery/discovery/', async (route) => {
    const response = await route.fetch()
    const read = await response.json()
    await route.fulfill({ response, json: { ...read, phases: read.phases.map(phase => ({ ...phase, language: 'en' })) } })
  })
  await page.goto(address(data, 'REQ-002'), { waitUntil: 'domcontentloaded' })
  const row = caseAt(page, data, 'REQ-002')
  await expect(page).toHaveURL(inEnglish(address(data, 'REQ-002')))
  for (const label of ['Description', 'Who does it', 'Steps']) await expect(row).toContainText(label)

  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(row).toContainText('Who does it')
  await expect(page).toHaveURL(inEnglish(address(data, 'REQ-002')))
})

// Los enlaces que ya se enviaron con la dirección anterior abren el mismo caso.
test('a link of the previous page opens its requirement in the delivery', {
  tag: [...PLATFORM_LEGACY_ROUTE_REDIRECTS, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the previous address is the behaviour under test)
  // quality: allow-no-interaction (what matters is where the previous address arrives)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticate(page, request, data)
  await page.goto(address(data, 'REQ-003', 'requirements'), { waitUntil: 'domcontentloaded' })
  await expect(caseAt(page, data, 'REQ-003').getByTestId('requirement-toggle')).toBeFocused()
  await expect(page).toHaveURL(address(data, 'REQ-003'))
})

test('a delivery written by hand stays below, with its own answers', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await start(page, request, testInfo, 'discovery-mixed')
  await expect(progress(page)).toHaveText('Ninguno aprobado · 4 por probar')
  await page.getByRole('button', { name: /Otras entregas\s*· 2 por responder/ }).click()
  await page.getByTestId(`delivery-review-open-${data.stage_id}`).click()
  await expect(page.getByTestId('delivery-review-form')).toContainText('Traslado entre sucursales')
})

test.describe('on a phone', () => {
  test.use({ viewport: PHONE, hasTouch: true })

  // La barra de arriba no puede quedar encima del título que se buscaba.
  test('a shared link leaves its title in sight', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the shared address is the behaviour under test)
    // quality: allow-no-interaction (what matters is what the address shows by itself)
    const data = await fixture(request, testInfo, 'discovery-delivered')
    await authenticate(page, request, data)
    await page.goto(address(data, 'REQ-002'), { waitUntil: 'domcontentloaded' })
    const title = caseAt(page, data, 'REQ-002').getByTestId('requirement-toggle')
    await expect(title).toContainText('Reservar un libro prestado')
    await expect(title).toBeFocused()
    await expect.poll(() => uncovered(title)).toBe(true)
  })

  // El aviso está arriba y ella abajo: si no la lleva hasta él, parece que el enlace no hizo nada.
  test('a link to a requirement that is not published takes her to the notice', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the shared address is the behaviour under test)
    // quality: allow-no-interaction (what matters is what the address shows by itself)
    const data = await fixture(request, testInfo, 'discovery-delivered')
    await authenticate(page, request, data)
    await page.goto(address(data, 'REQ-099'), { waitUntil: 'domcontentloaded' })
    const notice = page.getByTestId('delivery-case-unavailable')
    await expect(notice).toContainText('Ese caso no está disponible.')
    await expect(notice).toBeFocused()
    await expect.poll(() => uncovered(notice)).toBe(true)
  })

  test('a requirement that is withdrawn while she answers leaves her nothing to do', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
  }, async ({ page, request }, testInfo) => {
    const data = await start(page, request, testInfo)
    await page.getByTestId('delivery-next-case').click()
    const first = caseAt(page, data, 'REQ-001')
    await first.getByRole('radio', { name: /^Aprobar/ }).check()
    await teamWrites(request, data, 'REQ-001', { mode: 'withdraw' })

    await first.getByRole('button', { name: 'Guardar resultado' }).click()
    const notice = page.getByTestId('delivery-case-unavailable')
    await expect(notice).toHaveText('El equipo retiró este caso mientras respondías. No tienes que hacer nada.')
    await expect(notice).toBeFocused()
    await expect.poll(() => uncovered(notice)).toBe(true)
    await expect(first).toHaveCount(0)
    await expect(progress(page)).toHaveText('Ninguno aprobado · 3 por probar')
  })

  // De noche, el color de la marca es el mismo de la tarjeta: el botón más importante parecía texto suelto.
  test('saving an answer looks like a button in the dark', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
    await page.emulateMedia({ colorScheme: 'dark' })
    const data = await start(page, request, testInfo)
    await page.getByTestId('delivery-next-case').click()
    const save = caseAt(page, data, 'REQ-001').getByTestId('delivery-answer-save')
    expect(await textContrast(save, { fill: true })).toBeGreaterThanOrEqual(3)
    expect(await textContrast(save)).toBeGreaterThanOrEqual(4.5)
  })

  // Cada cuenta elige su color. Con uno de ellos los números quedaban blancos sobre blanco, y los pasos parecían un texto corrido.
  test('the steps keep their numbers when the colour of the account hides', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
    const data = await start(page, request, testInfo)
    await page.getByTestId('delivery-next-case').click()
    const row = caseAt(page, data, 'REQ-001')
    await row.evaluate((card) => {
      const [red, green, blue] = getComputedStyle(card).backgroundColor.match(/\d+/g)
      document.documentElement.style.setProperty('--color-text-brand-rgb', `${red} ${green} ${blue}`)
    })
    const step = row.getByTestId('requirement-steps').getByRole('listitem').first()
    expect(await textContrast(step, { marker: true })).toBeGreaterThanOrEqual(4.5)
    expect(await step.evaluate(item => Number(getComputedStyle(item, '::marker').fontWeight))).toBeGreaterThanOrEqual(700)
    expect(await textContrast(page.getByTestId('requirement-general-data').getByRole('heading').locator('svg').first())).toBeGreaterThanOrEqual(3)
  })

  // Al volver de reportar, ella sigue en el caso que estaba revisando, con lo que había escrito.
  test('coming back from a report finds the requirement and the words', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
  }, async ({ page, request }, testInfo) => {
    const data = await start(page, request, testInfo)
    await openGroup(page, 'roles/bibliotecario')
    const row = caseAt(page, data, 'REQ-003')
    await row.getByTestId('requirement-toggle').click()
    await row.getByRole('radio', { name: /^Rechazar/ }).check()
    await row.getByTestId('delivery-answer-why').fill('No calcula la fecha.')
    await row.getByRole('link', { name: 'Reportar un problema con una imagen' }).click()
    await expect(page.getByPlaceholder('¿Qué está fallando?')).toHaveValue('Prestar un ejemplar')
    await page.locator('form').getByRole('button', { name: 'Reportar bug', exact: true }).click()
    await expect(page.getByPlaceholder('¿Qué está fallando?')).toHaveCount(0)
    await page.goBack()
    await expect(row.getByTestId('delivery-answer-why')).toHaveValue('No calcula la fecha.')
    await expect(row.getByTestId('requirement-toggle')).toBeFocused()
    // quality: allow-fragile-selector (Vue puts this class only while a page arrives: what counts is where it stays)
    await expect(page.locator('.page-enter-active')).toHaveCount(0)
    expect(await uncovered(row.getByTestId('requirement-toggle'))).toBe(true)
  })

  test('long emails keep their copy button beside them', {
    tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
    await start(page, request, testInfo)
    const accounts = (await openGroup(page, 'roles/bibliotecario')).getByTestId('requirement-test-data').first()
    // Four data would push the cases down, so they wait folded.
    await accounts.getByTestId('requirement-data-toggle').click()
    await expect(accounts.locator('code')).toHaveText([/^nora/, /^juan/, /^ana/, /^leo/])
    expect(await copyButtonsBeside(accounts)).toEqual([true, true, true, true])
    await expect(accounts.locator('dd').filter({ hasText: 'Ana Lucía Vega' })).toHaveCSS('border-top-width', '1px')
  })

  for (const screen of [PHONE.width, 320]) {
    test(`Appi covers nothing of a requirement in a screen of ${screen}`, {
      tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
    }, async ({ page, request }, testInfo) => {
      // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
      await page.setViewportSize({ width: screen, height: PHONE.height })
      const data = await start(page, request, testInfo)
      await page.getByTestId('delivery-next-case').click()
      await expect(caseAt(page, data, 'REQ-001').getByRole('button', { name: 'Guardar resultado' })).toBeVisible()
      await expect(page.getByTestId('appi-launcher')).toBeVisible()
      expect(await underAppi(page)).toEqual([])
    })

    test(`help opens with a finger inside a screen of ${screen}`, {
      tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
    }, async ({ page, request }, testInfo) => {
      // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
      await page.setViewportSize({ width: screen, height: PHONE.height })
      await start(page, request, testInfo)
      await openGroup(page, 'roles/bibliotecario')
      await page.getByRole('button', { name: 'Ayuda sobre Datos de prueba de Bibliotecario' }).tap()
      const bubble = page.getByRole('tooltip')
      await expect(bubble).toContainText('Cada caso te dice cuáles usa.')
      const { x, width } = await bubble.boundingBox()
      expect([x >= 0, x + width <= screen]).toEqual([true, true])
      await page.keyboard.press('Escape')
      await expect(bubble).toHaveCount(0)
    })
  }
})

// La guía recuerda a quien la cerró.
test('the guide stays closed for whoever closed it', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  await start(page, request, testInfo)
  const guide = page.getByTestId('platform-guide-delivery-cases')
  await expect(guide.getByRole('listitem')).toHaveCount(5)
  await guide.getByRole('button', { name: 'Cómo revisar un caso' }).click()
  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(guide.getByRole('button')).toHaveAttribute('aria-expanded', 'false')
  await expect(guide.getByRole('listitem')).toHaveCount(0)
})

test('nothing published says that the team will tell', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-private')
  const session = await authenticate(page, request, data)
  await openProject(page, data)
  await page.getByRole('link', { name: 'Entregas', exact: true }).click()
  await expect(page.getByTestId('delivery-nothing')).toContainText('Te avisaremos por correo')
  const reading = await request.get(`${backendUrl}/api/accounts/projects/${data.project.id}/delivery/discovery/`, {
    headers: { Authorization: `Bearer ${session.tokens.access}` },
  })
  expect(await reading.json()).toEqual({ phases: [], count: 0, general: [], dimensions: [], requirements: [] })
})

// Este proyecto mostraba su levantamiento entero con el interruptor de antes. Quien guardó esa dirección entiende qué pasó.
test('the address of a discovery that used to be shared explains itself', {
  tag: [...PLATFORM_LEGACY_ROUTE_REDIRECTS, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the previous address is the behaviour under test)
  // quality: allow-no-interaction (what matters is what the previous address shows)
  const data = await fixture(request, testInfo, 'discovery-private')
  await authenticate(page, request, data)
  await page.goto(address(data, 'REQ-002', 'requirements'), { waitUntil: 'domcontentloaded' })
  await expect(page.getByTestId('delivery-nothing')).toContainText('Todavía no hay nada para probar')
  await expect(page.getByTestId('project-deliveries')).not.toContainText('Reservar un libro prestado')
  expect(new URL(page.url()).pathname).toBe(`/es-co/platform/projects/${data.project.id}/delivery`)
})

test('another client cannot open the shared address', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (a borrowed address is the only way in for somebody else)
  // quality: allow-no-interaction (the refusal itself is the behaviour under test)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  const session = await authenticate(page, request, data, 'foreign_client')
  await page.goto(address(data, 'REQ-002'), { waitUntil: 'domcontentloaded' })
  await expect(page.getByTestId('project-access-error')).toBeVisible()
  await expect(page.getByText('Biblioteca del Parque')).toHaveCount(0)
  const response = await request.get(`${backendUrl}/api/accounts/projects/${data.project.id}/delivery/discovery/`, {
    headers: { Authorization: `Bearer ${session.tokens.access}` },
  })
  expect(response.status()).toBe(404)
})

test('client recovers after the server fails', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:failure'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticate(page, request, data)
  await openProject(page, data)
  await page.route('**/delivery/discovery/', route => route.fulfill({ status: 500, body: '{}' }), { times: 1 })
  await page.getByRole('link', { name: 'Entregas', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('No se pudieron cargar las entregas.')
  await page.getByRole('button', { name: 'Reintentar' }).click()
  await expect(page.getByTestId('requirement-count')).toHaveText('4 casos')
})
