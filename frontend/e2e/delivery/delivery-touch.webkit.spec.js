/**
 * The first visit of a client with an iPhone, over the real API and a disposable database. Safari gives a touch in its own
 * way, and the guide opens by itself: if its buttons did not answer, nobody could go on or leave.
 */
import { test, expect } from '../helpers/test.js'
import { waitForNuxtApp } from '../helpers/navigation.js'
import { PLATFORM_DELIVERY_CASES, PLATFORM_GUIDED_TOUR_DELIVERY } from '../helpers/flow-tags.js'
import { authenticate, fixture, frontendUrl } from './helpers.js'

test.setTimeout(90_000)

const STEPS = ['delivery-progress', 'delivery-case', 'delivery-result']
const GUIDE = {
  id: 9, slug: 'platform-delivery', context: 'delivery', kind: 'onboarding', revision: 1, status: '', last_step: '',
  content: { title_es: 'Cómo revisar tus entregas', title_en: 'How to review your deliveries', steps: STEPS.map(target => ({
    target, title_es: `Paso ${target}`, title_en: `Step ${target}`, description_es: 'Explicación.', description_en: 'Explanation.' })) },
}

/** How light the middle of a control is painted, from 0 to 255: the look that a browser gives it is not in its styles. */
async function lightOf(page, control) {
  const picture = (await control.screenshot()).toString('base64')
  return page.evaluate(async (data) => {
    const image = new Image()
    image.src = `data:image/png;base64,${data}`
    await image.decode()
    const ink = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d')
    ink.drawImage(image, image.width * 0.6, image.height / 2, 1, 1, 0, 0, 1, 1)
    return Math.max(...ink.getImageData(0, 0, 1, 1).data.slice(0, 3))
  }, picture)
}

/** Only the guide is simulated: a disposable database has no published ones. */
async function firstVisit(page, request, testInfo) {
  const data = await fixture(request, testInfo, 'discovery-delivered')
  await authenticate(page, request, data)
  const guide = { ...GUIDE }
  await page.route('**/api/platform/help/**', async (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { tour_enabled: true, video_enabled: false, tours: [guide] } })
    Object.assign(guide, { status: route.request().postDataJSON().status })
    return route.fulfill({ json: { status: guide.status } })
  })
  await page.goto(`${frontendUrl}/es-co/platform/projects`, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await page.getByTestId(`project-card-${data.project.id}`).tap()
  await page.getByRole('link', { name: 'Entregas', exact: true }).tap()
  await expect(page.getByTestId('platform-tour-popover')).toContainText('Paso delivery-progress')
  return { data, guide }
}

test('the guide goes on with a finger and leaves her answering the requirement', {
  tag: [...PLATFORM_GUIDED_TOUR_DELIVERY, ...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const { data, guide } = await firstVisit(page, request, testInfo)
  const popover = page.getByTestId('platform-tour-popover')
  for (const step of STEPS) {
    await expect(popover).toContainText(`Paso ${step}`)
    await page.getByTestId('platform-tour-next').tap()
  }
  await expect(popover).toHaveCount(0)
  await expect.poll(() => guide.status).toBe('completed')

  const first = page.locator(`[data-requirement="${data.discovery.first}-REQ-001"]`)
  await first.getByTestId('delivery-answer-approved').tap()
  await first.getByRole('button', { name: 'Guardar resultado' }).tap()
  await expect(first.getByTestId('delivery-answer-result')).toContainText('Listo, quedó aprobado.')
})

// Un dedo rápido toca dos veces: el segundo toque cae donde estaba el globo, que ya se movió.
test('a quick double touch goes on one step and leaves the guide open', {
  tag: [...PLATFORM_GUIDED_TOUR_DELIVERY, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const { guide } = await firstVisit(page, request, testInfo)
  const { x, y, width, height } = await page.getByTestId('platform-tour-next').boundingBox()
  await page.touchscreen.tap(x + width / 2, y + height / 2)
  await page.touchscreen.tap(x + width / 2, y + height / 2)

  await expect(page.getByTestId('platform-tour-popover')).toContainText('Paso delivery-case')
  // It is still open, and only one step further: the next one is the last.
  await page.getByTestId('platform-tour-next').tap()
  await expect(page.getByTestId('platform-tour-popover')).toContainText('Paso delivery-result')
  await expect.poll(() => guide.status).toBe('in_progress')
})

test('a touch around the guide leaves it for good', {
  tag: [...PLATFORM_GUIDED_TOUR_DELIVERY, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const { guide } = await firstVisit(page, request, testInfo)
  await page.touchscreen.tap(5, 5)
  await expect(page.getByTestId('platform-tour-popover')).toHaveCount(0)
  await expect.poll(() => guide.status).toBe('skipped')

  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(page.getByTestId('delivery-progress')).toBeVisible()
  await expect(page.getByTestId('platform-tour-popover')).toHaveCount(0)
})

// Safari pinta una lista a su manera: en modo oscuro salía blanca, con la letra blanca.
test('the list to group the requirements is dark in the dark', {
  tag: [...PLATFORM_DELIVERY_CASES, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the delivery is reached through the project menu)
  await page.emulateMedia({ colorScheme: 'dark' })
  await firstVisit(page, request, testInfo)
  await page.getByTestId('platform-tour-skip').tap()
  const list = page.getByRole('combobox', { name: 'Ver por' })
  await list.scrollIntoViewIfNeeded()
  expect(await lightOf(page, list)).toBeLessThan(100)
})
