/** The link of a case, and the session that opens it, when the server stumbles or closes it. Real API, JWT and database. */
import { test, expect } from '../helpers/test.js'
import { PLATFORM_DELIVERY_CASES, PLATFORM_LOGIN } from '../helpers/flow-tags.js'
import { waitForNuxtApp } from '../helpers/navigation.js'
import { setPlatformAuth } from '../helpers/platform-auth.js'
import { selectProposalDestination } from '../helpers/proposal-navigation.js'
import { textContrast } from '../helpers/text-contrast.js'
import { authenticate, authenticatePanel, fixture, frontendUrl } from './helpers.js'

test.setTimeout(60_000)

const API = /^https?:\/\/[^/]+\/api\//
const link = (data, req) => `${frontendUrl}/es-co/platform/projects/${data.project.id}/delivery?caso=${data.discovery.first}-${req}`
const caseAt = (page, data, req) => page.locator(`[data-requirement="${data.discovery.first}-${req}"]`)
/** Until `page.unroute`, the server answers like one that is restarting. */
const takeDown = (page, url = API) => page.route(url, route => route.fulfill({ status: 503, contentType: 'text/html', body: '<html><title>503</title></html>' }))

async function openCase(page, request, testInfo, req) {
  const data = await fixture(request, testInfo, 'discovery-delivered')
  const session = await authenticate(page, request, data)
  await page.goto(link(data, req), { waitUntil: 'domcontentloaded' })
  await expect(caseAt(page, data, req).getByTestId('requirement-toggle')).toBeFocused()
  return { data, session }
}

// Abría el enlace de un caso durante una publicación y perdía la dirección, y con ella el caso.
test('the link of a case waits in its address until the server answers', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:failure'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the behaviour under test)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticate(page, request, data)
  await takeDown(page)
  await page.goto(link(data, 'REQ-003'), { waitUntil: 'domcontentloaded' })
  const notice = page.getByRole('alert')
  await expect(notice).toContainText('No pudimos comprobar tu acceso')
  await expect(page).toHaveURL(link(data, 'REQ-003'))
  await expect(page.getByRole('navigation')).toHaveCount(0)

  await page.unroute(API)
  await notice.getByRole('button', { name: 'Reintentar' }).click()
  await expect(caseAt(page, data, 'REQ-003').getByTestId('requirement-toggle')).toBeFocused()
  await expect(page).toHaveURL(link(data, 'REQ-003'))
})

// Un acceso vencido sí se cierra, y en el acto. Al entrar otra vez, vuelve al caso que pidió.
test('an expired session comes back to the same case after signing in', {
  tag: [...PLATFORM_LOGIN, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the behaviour under test)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  const { user } = await authenticate(page, request, data)
  await setPlatformAuth(page, { user, accessToken: 'expired', refreshToken: 'expired' })
  await page.goto(link(data, 'REQ-003'), { waitUntil: 'domcontentloaded' })
  await expect(page).toHaveURL(/\/platform\/login\?redirect=/)

  await page.getByLabel('Email').fill(data.client.email)
  await page.getByLabel(/Contraseña|Password/).first().fill(data.client.password)
  await page.keyboard.press('Enter')
  await expect(caseAt(page, data, 'REQ-003').getByTestId('requirement-toggle')).toBeFocused()
  await expect(page).toHaveURL(link(data, 'REQ-003'))
})

// El ingreso siempre es claro. Desde el panel oscuro, y sin haber entrado a la plataforma, la letra llegaba clara también.
test('the sign-in can be read when it is opened from the dark panel', {
  tag: [...PLATFORM_LOGIN, '@role:guest', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the proposal editor is the entry point; the link to the deliveries is in its discovery)
  // quality: allow-flow-tag-mismatch (what is checked is that the form can be read, before anybody types in it)
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticatePanel(page, data)
  await page.addInitScript(() => localStorage.setItem('projectapp-dark-mode', 'true'))
  await page.goto(`${frontendUrl}/es-co/panel/proposals/${data.discovery.first}/edit`, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await selectProposalDestination(page, 'proposal', 'requirements-discovery')
  await expect(page.locator('html')).toHaveClass(/dark/)

  await page.getByTestId('requirement-open-delivery').click()
  const title = page.getByRole('heading', { name: 'Inicia sesión' })
  await expect(title).toBeVisible()
  await expect.poll(() => textContrast(title)).toBeGreaterThanOrEqual(4.5)
})

test('a tab that finds the server down leaves the other one working', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:failure'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the second tab opens a shared address)
  const { data } = await openCase(page, request, testInfo, 'REQ-001')
  const other = await page.context().newPage()
  await takeDown(other)
  await other.goto(link(data, 'REQ-002'), { waitUntil: 'domcontentloaded' })
  await expect(other.getByRole('alert')).toContainText('Tu sesión sigue abierta')

  await caseAt(page, data, 'REQ-001').getByRole('radio', { name: /^Aprobar/ }).check()
  await caseAt(page, data, 'REQ-001').getByRole('button', { name: 'Guardar resultado' }).click()
  await expect(page.getByTestId('delivery-progress-text')).toHaveText('1 aprobado · 3 por probar')
})

// Prueba en otra pestaña y vuelve a responder. Si justo ahí el servidor no contestaba, perdía la página.
test('what she was writing is still there when she comes back in a bad moment', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:failure'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the shortest way to the case that she answers)
  const { data } = await openCase(page, request, testInfo, 'REQ-001')
  const answer = caseAt(page, data, 'REQ-001')
  await answer.getByRole('radio', { name: /^Rechazar/ }).check()
  await answer.getByTestId('delivery-answer-why').fill('No aparece el estante.')
  const comeBack = async () => {
    const asked = page.waitForResponse('**/api/platform/features/')
    await page.evaluate(() => window.dispatchEvent(new Event('focus')))
    return (await asked).status()
  }

  await takeDown(page, '**/api/platform/features/')
  expect(await comeBack()).toBe(503)
  await page.unroute('**/api/platform/features/')
  // The second return is what gives time to the first one: if it had taken her out, she would not be here.
  expect(await comeBack()).toBe(200)
  await expect(answer.getByTestId('delivery-answer-why')).toHaveValue('No aparece el estante.')
})
