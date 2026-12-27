/** The client reads what the team shares, over the real API, JWT and a disposable database. */
import { test, expect } from '../helpers/test.js'
import { waitForNuxtApp } from '../helpers/navigation.js'
import { PLATFORM_PROJECT_REQUIREMENTS } from '../helpers/flow-tags.js'
import { copyButtonsBeside } from '../helpers/requirement-outline.js'
import { authenticate, backendUrl, fixture, frontendUrl } from './helpers.js'

test.setTimeout(60_000)

async function openProject(page, data) {
  await page.goto(`${frontendUrl}/es-co/platform/projects`, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await page.getByTestId(`project-row-${data.project.id}`).or(page.getByTestId(`project-card-${data.project.id}`)).click()
  await expect(page.getByRole('link', { name: 'Entregas', exact: true })).toBeVisible()
}

async function openRequirements(page, data) {
  await openProject(page, data)
  await page.getByRole('link', { name: 'Levantamiento', exact: true }).click()
  await expect(page.getByTestId('requirement-outline')).toBeVisible()
}

const PHONE = { width: 390, height: 844 }
const address = (data, req = '') => `${frontendUrl}/es-co/platform/projects/${data.project.id}/requirements${req && `?caso=${data.discovery.first}-${req}`}`
const place = (page, key) => page.locator(`[data-node="${key}"]`)
const requirement = (scope, data, req) => scope.locator(`[data-requirement="${data.discovery.first}-${req}"]`)
/** Whether nothing covers a title, not even the bars that stay on top. */
const uncovered = title => title.evaluate((button) => {
  const { left, top } = button.getBoundingClientRect()
  return button.contains(document.elementFromPoint(left + 24, top + 4))
})
/** Reads the clipboard like a person does: by pasting it. */
async function pasted(page) {
  const search = page.getByRole('searchbox', { name: 'Buscar' })
  await search.fill('')
  await search.press('ControlOrMeta+V')
  return search.inputValue()
}

test('client reads the shared discovery from the project menu', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the discovery is reached through the project menu)
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  await expect(page.getByTestId('requirement-general-data')).toContainText('https://pruebas.example.test')
  await expect(page.getByTestId('requirement-body')).toHaveCount(0)
  const row = requirement(place(page, 'roles/lector'), data, 'REQ-002')
  await row.getByRole('button', { name: /Reservar un libro prestado/ }).click()
  await expect(row.getByRole('heading', { level: 6 })).toHaveText([
    'Descripción', 'Roles', 'Flujo', 'Resultado esperado', 'Datos de prueba de este caso · 6', 'También sirven'])
  await expect(row.locator('ol > li')).toHaveCount(3)
  await expect(page.getByTestId('requirement-outline')).not.toContainText(/Soporte interno|Nota interna|Consultar el inventario/)
})

test('a requirement of two places is whole only once', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the discovery is reached through the project menu)
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  const librarian = place(page, 'roles/bibliotecario')
  await expect(librarian).toContainText('También aplica aquí')
  const reference = requirement(librarian, data, 'REQ-002')
  await reference.getByRole('button').first().click()
  await expect(reference).toContainText('Recibe un aviso cuando vuelve.')
  await page.getByTestId('requirement-close-all').click()
  await page.getByTestId('requirement-open-all').click()
  await expect(page.getByTestId('requirement-body')).toHaveCount(4)
})

test('client copies the email apart from its covered password', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
}, async ({ page, request, context }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-shared')
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: frontendUrl })
  await authenticate(page, request, data)
  await openRequirements(page, data)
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
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  const account = place(page, 'roles/bibliotecario').getByTestId('requirement-test-data').first()
  await expect(account).not.toContainText(data.discovery.password)
  await account.getByRole('button', { name: 'Ver contraseña' }).click()
  await expect(account.getByTestId('requirement-password')).toHaveText(data.discovery.password)
  await account.getByRole('button', { name: 'Ocultar contraseña' }).click()
  await expect(account).not.toContainText(data.discovery.password)
})

test('client finds a requirement by its test data', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('sara.valentina')
  await expect(page.getByTestId('requirement-count')).toHaveText('1 caso')
  await expect(page.getByTestId('requirement-body')).toContainText('Trabajo del colegio')
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('')
  await expect(page.getByTestId('requirement-count')).toHaveText('4 casos')
  await expect(page.getByTestId('requirement-body')).toHaveCount(0)
})

// Un enlace compartido sirve también a quien todavía no ha iniciado sesión.
test('a shared link opens its requirement after signing in', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the shared address is the behaviour under test)
  const data = await fixture(request, testInfo, 'discovery-shared')
  await page.goto(address(data, 'REQ-003'), { waitUntil: 'domcontentloaded' })
  await page.getByLabel('Email').fill(data.client.email)
  await page.getByLabel(/Contraseña|Password/).first().fill(data.client.password)
  await page.keyboard.press('Enter')
  const row = requirement(place(page, 'roles/bibliotecario'), data, 'REQ-003')
  await expect(row.getByTestId('requirement-body')).toContainText('El préstamo queda registrado')
  await expect(row.getByTestId('requirement-toggle')).toBeFocused()
})

test.describe('on a phone', () => {
  test.use({ viewport: PHONE, hasTouch: true })

  // La barra de arriba no puede quedar encima del título que se buscaba.
  test('a shared link leaves its title in sight', {
    tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the shared address is the behaviour under test)
    // quality: allow-no-interaction (what matters is what the address shows by itself)
    const data = await fixture(request, testInfo, 'discovery-shared')
    await authenticate(page, request, data)
    await page.goto(address(data, 'REQ-002'), { waitUntil: 'domcontentloaded' })
    const title = requirement(place(page, 'roles/lector'), data, 'REQ-002').getByTestId('requirement-toggle')
    await expect(title).toContainText('Reservar un libro prestado')
    await expect(title).toBeFocused()
    await expect.poll(() => uncovered(title)).toBe(true)
  })

  // Al volver de reportar, el cliente sigue en el caso que estaba revisando.
  test('coming back from a report finds its requirement open', {
    tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
  }, async ({ page, request }, testInfo) => {
    const data = await fixture(request, testInfo, 'discovery-shared')
    await authenticate(page, request, data)
    await openRequirements(page, data)
    const row = requirement(place(page, 'roles/bibliotecario'), data, 'REQ-003')
    await row.getByTestId('requirement-toggle').click()
    await row.getByRole('link', { name: 'Reportar un problema' }).click()
    await page.locator('form').getByRole('button', { name: 'Reportar bug', exact: true }).click()
    await expect(page.getByPlaceholder('¿Qué está fallando?')).toHaveCount(0)
    await page.goBack()
    await expect(row.getByTestId('requirement-body')).toContainText('El préstamo queda registrado')
    await expect(row.getByTestId('requirement-toggle')).toBeFocused()
    // quality: allow-fragile-selector (Vue puts this class only while a page arrives: what counts is where it stays)
    await expect(page.locator('.page-enter-active')).toHaveCount(0)
    expect(await uncovered(row.getByTestId('requirement-toggle'))).toBe(true)
  })

  test('long emails keep their copy button beside them', {
    tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:display'],
  }, async ({ page, request }, testInfo) => {
    // quality: allow-deep-link (the authenticated projects list is the entry point; the discovery is reached through the project menu)
    const data = await fixture(request, testInfo, 'discovery-shared')
    await authenticate(page, request, data)
    await openRequirements(page, data)
    const accounts = place(page, 'roles/bibliotecario').getByTestId('requirement-test-data').first()
    await expect(accounts.locator('code')).toHaveText([/^nora/, /^juan/, /^ana/, /^leo/])
    expect(await copyButtonsBeside(accounts)).toEqual([true, true, true, true])
    await expect(accounts.locator('dd').filter({ hasText: 'Ana Lucía Vega' })).toHaveCSS('border-top-width', '1px')
  })

  for (const screen of [PHONE.width, 320]) {
    test(`help opens with a finger inside a screen of ${screen}`, {
      tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:display'],
    }, async ({ page, request }, testInfo) => {
      // quality: allow-deep-link (the authenticated projects list is the entry point; the discovery is reached through the project menu)
      await page.setViewportSize({ width: screen, height: PHONE.height })
      const data = await fixture(request, testInfo, 'discovery-shared')
      await authenticate(page, request, data)
      await openRequirements(page, data)
      await page.getByRole('button', { name: 'Ayuda sobre Datos de prueba de Bibliotecario' }).tap()
      const bubble = page.getByRole('tooltip')
      await expect(bubble).toHaveText('Sirven para los casos que están debajo. Cópialos de aquí cuando un caso los necesite.')
      const { x, width } = await bubble.boundingBox()
      expect([x >= 0, x + width <= screen]).toEqual([true, true])
      await page.keyboard.press('Escape')
      await expect(bubble).toHaveCount(0)
    })
  }
})

// La guía recuerda a quien la cerró.
test('the guide stays closed for whoever closed it', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the discovery is reached through the project menu)
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  const guide = page.getByTestId('platform-guide-requirements')
  await expect(guide.getByRole('listitem')).toHaveCount(6)
  await guide.getByRole('button', { name: 'Cómo revisar un caso' }).click()
  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(guide.getByRole('button')).toHaveAttribute('aria-expanded', 'false')
  await expect(guide.getByRole('listitem')).toHaveCount(0)
})

// Lo que la guía promete existe: el cliente registra sus resultados en «Entregas».
test('the guide sends results to where they are recorded', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:display'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (the authenticated projects list is the entry point; the discovery is reached through the project menu)
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  await expect(page.getByTestId('platform-guide-requirements')).toContainText('Tus resultados se registran en «Entregas»')
  await page.getByRole('link', { name: 'Entregas', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Registrar resultados' })).toBeVisible()
})

// El reporte llega con el caso y el entorno de pruebas puestos, y queda en la lista de «Bugs».
test('client reports a problem with the requirement already named', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:success'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openRequirements(page, data)
  const row = requirement(place(page, 'roles/lector'), data, 'REQ-002')
  await row.getByRole('button', { name: /Reservar un libro prestado/ }).click()
  await row.getByRole('link', { name: 'Reportar un problema' }).click()
  await expect(page.getByPlaceholder('¿Qué está fallando?')).toHaveValue('REQ-002 · Reservar un libro prestado')
  await page.getByPlaceholder('¿Qué pasa realmente?').fill('No aparece en la fila.')
  await page.locator('form').getByRole('button', { name: 'Reportar bug', exact: true }).click()
  await expect(page.getByPlaceholder('¿Qué está fallando?')).toHaveCount(0)
  await expect(page.getByRole('row', { name: /REQ-002 · Reservar un libro prestado/ })).toContainText('Staging')
  await expect(page.getByTestId('platform-guide-reports')).toContainText('Qué contar:')
})

test('a private discovery is not offered', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-private')
  await authenticate(page, request, data)
  await openProject(page, data)
  await expect(page.getByRole('link', { name: 'Levantamiento', exact: true })).toHaveCount(0)
  await page.goto(address(data), { waitUntil: 'domcontentloaded' })
  await expect(page.getByTestId('project-requirements-unavailable')).toContainText('no está disponible')
})

test('another client cannot open the shared address', {
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:error'],
}, async ({ page, request }, testInfo) => {
  // quality: allow-deep-link (a borrowed address is the only way in for somebody else)
  // quality: allow-no-interaction (the refusal itself is the behaviour under test)
  const data = await fixture(request, testInfo, 'discovery-shared')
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
  tag: [...PLATFORM_PROJECT_REQUIREMENTS, '@role:platform-client', '@outcome:failure'],
}, async ({ page, request }, testInfo) => {
  const data = await fixture(request, testInfo, 'discovery-shared')
  await authenticate(page, request, data)
  await openProject(page, data)
  await page.route('**/delivery/discovery/', route => route.fulfill({ status: 500, body: '{}' }), { times: 1 })
  await page.getByRole('link', { name: 'Levantamiento', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('No pudimos cargar el levantamiento.')
  await page.getByRole('button', { name: 'Reintentar' }).click()
  await expect(page.getByTestId('requirement-count')).toHaveText('4 casos')
})
