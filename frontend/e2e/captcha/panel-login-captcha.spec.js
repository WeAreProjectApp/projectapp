import { test, expect } from '../helpers/test.js'
import { mockCaptchaProvider, captchaCredentials } from '../helpers/captcha.js'
import { ADMIN_LOGIN } from '../helpers/flow-tags.js'
import { contrastRatio } from '../../utils/themeContrast.js'

function opaqueRgbToHex(color) {
  const channels = color.match(/^rgb\((\d+), (\d+), (\d+)\)$/)?.slice(1)
  if (!channels) throw new Error(`Expected an opaque sRGB color, got ${color}`)
  return '#' + channels.map(channel => Number(channel).toString(16).padStart(2, '0')).join('')
}

async function expectTitleContrast(title) {
  const { foreground, background } = await title.evaluate(link => {
    const foreground = getComputedStyle(link).color
    // The anchor and heading are transparent. Take the first painted surface.
    for (let surface = link; surface; surface = surface.parentElement) {
      const background = getComputedStyle(surface).backgroundColor
      if (background !== 'rgba(0, 0, 0, 0)') return { foreground, background }
    }
    throw new Error('The login title has no painted background')
  })
  const ratio = contrastRatio(opaqueRgbToHex(foreground), opaqueRgbToHex(background))
  expect(ratio, `Login title contrast: ${foreground} on ${background}`).toBeGreaterThanOrEqual(4.5)
}

test.describe('Panel CAPTCHA', () => {
  test.setTimeout(60_000)

  async function openLogin(page) {
    await page.goto('/admin/login/?next=/api/auth/check/', { waitUntil: 'domcontentloaded' })
    await page.getByLabel('Usuario', { exact: true }).fill(captchaCredentials.email)
    await page.getByLabel('Contraseña', { exact: true }).fill(captchaCredentials.password)
  }

  async function openLoginFromPanel(page) {
    await page.goto('/es-co/panel/login?next=%2Fapi%2Fauth%2Fcheck%2F', { waitUntil: 'domcontentloaded' })
    await page.getByRole('link', { name: 'Entrar con contraseña', exact: true }).click()
    await page.getByLabel('Usuario', { exact: true }).fill(captchaCredentials.email)
    await page.getByLabel('Contraseña', { exact: true }).fill(captchaCredentials.password)
  }

  test('opens the native challenge from the panel entry on mobile', {
    tag: [...ADMIN_LOGIN, '@outcome:display', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId)
    await page.setViewportSize({ width: 360, height: 800 })
    // quality: allow-deep-link (the public panel entry is the start; its real link opens Django login)
    await page.goto('/es-co/panel/login', { waitUntil: 'domcontentloaded' })

    await page.getByRole('link', { name: 'Entrar con contraseña', exact: true }).click()
    await page.getByLabel('Usuario', { exact: true }).fill(captchaCredentials.email)
    await page.getByLabel('Contraseña', { exact: true }).fill(captchaCredentials.password)

    await expect(page).toHaveURL(/\/admin\/login\//)
    await expect(page.getByRole('checkbox', { name: 'No soy un robot (prueba)' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toBeDisabled()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  })


  const viewports = [
    { label: '320px', width: 320, height: 800 },
    { label: 'desktop', width: 1536, height: 639 },
  ]

  for (const { colorScheme, cardColor } of [
    { colorScheme: 'light', cardColor: 'rgb(255, 255, 255)' },
    { colorScheme: 'dark', cardColor: 'rgb(0, 41, 33)' },
  ]) {
    for (const { label, width, height } of viewports) {
      test(`keeps the login title readable at ${label} in ${colorScheme} mode`, {
        tag: [...ADMIN_LOGIN, '@outcome:display', '@role:admin'],
      }, async ({ page }, testInfo) => {
        await page.emulateMedia({ colorScheme })
        await page.setViewportSize({ width, height })
        await mockCaptchaProvider(page, testInfo.testId)
        // quality: allow-deep-link (the public panel login is the entry point and its password link opens Django)
        await openLoginFromPanel(page)

        const themeToggle = page.locator('#branding .theme-toggle')
        await expect(themeToggle).toBeVisible()
        await page.waitForLoadState('load')
        await themeToggle.click()
        await themeToggle.click()
        await expect(page.locator('html')).toHaveAttribute('data-theme', colorScheme)

        const name = 'Administración de ProjectApp'
        const title = page.getByRole('heading', { name, exact: true })
          .getByRole('link', { name, exact: true })
        await expect(title).toBeVisible()
        await expectTitleContrast(title)
        await expect(page.locator('#container')).toHaveCSS('background-color', cardColor)
        await expect(page.getByRole('checkbox', { name: 'No soy un robot (prueba)' })).toBeInViewport()
        await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toBeInViewport()
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)

        await themeToggle.focus()
        await page.keyboard.press('Shift+Tab')
        await expect(title).toBeFocused()
        await expect(title).toHaveCSS('outline-style', 'solid')
        await expect(title).toHaveCSS('outline-width', '2px')
        await expectTitleContrast(title)

        await page.getByLabel('Usuario', { exact: true }).focus()
        await page.keyboard.press('Tab')
        const password = page.getByLabel('Contraseña', { exact: true })
        await expect(password).toBeFocused()
        await expect(password).toHaveCSS('outline-style', 'solid')
        await expect(password).toHaveCSS('outline-width', '2px')
      })
    }
  }

  test('opens alternate sign-in from Django login', {
    tag: [...ADMIN_LOGIN, '@outcome:display', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId)
    // quality: allow-deep-link (the public panel login is the entry point and its password link opens Django)
    await openLoginFromPanel(page)

    await page.getByRole('link', { name: 'Entrar con código por correo o Google' }).click()

    await expect(page).toHaveURL(/\/panel\/login(?:\?|$)/)
    expect(new URL(page.url()).searchParams.get('next')).toBe('/api/auth/check/')
    const alternatives = page.getByRole('region', { name: 'Otras formas de iniciar sesión' })
    await expect(alternatives.getByRole('tab', { name: 'Código por correo' })).toBeVisible()
    await alternatives.getByRole('tab', { name: 'Google', exact: true }).click()
    await expect(alternatives.getByRole('button', { name: 'Continuar con Google' })).toBeVisible()
  })

  test('recovers the native widget after a failed script load', {
    tag: [...ADMIN_LOGIN, '@outcome:failure', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId, { failScript: true })
    await openLogin(page)
    await expect(page.getByRole('status')).toContainText('No pudimos cargar el captcha')
    await page.unroute('https://www.google.com/recaptcha/api.js*')
    await mockCaptchaProvider(page, testInfo.testId)

    await page.getByRole('button', { name: 'Reintentar' }).click()
    await page.getByRole('checkbox', { name: 'No soy un robot (prueba)' }).check()

    await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toBeEnabled()
  })

  test('creates a staff session after solving the challenge', {
    tag: [...ADMIN_LOGIN, '@outcome:success', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId)
    await openLogin(page)
    await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toBeDisabled()

    await page.getByRole('checkbox', { name: 'No soy un robot (prueba)' }).check()
    await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click()

    await expect(page).toHaveURL(/\/api\/auth\/check\/$/)
    const response = await page.request.get('/api/auth/check/')
    expect(response.status()).toBe(200)
  })

  test('rejects an invalid challenge on the server', {
    tag: [...ADMIN_LOGIN, '@outcome:error', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId, { mode: 'invalid' })
    await openLogin(page)

    await page.getByRole('checkbox', { name: 'No soy un robot (prueba)' }).check()
    await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click()

    await expect(page.getByRole('alert')).toContainText('Verificación de captcha fallida')
    await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toBeDisabled()
  })

  test('keeps the form available for retry during a provider outage', {
    tag: [...ADMIN_LOGIN, '@outcome:failure', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId, { mode: 'unavailable' })
    await openLogin(page)

    await page.getByRole('checkbox', { name: 'No soy un robot (prueba)' }).check()
    await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click()

    await expect(page.getByRole('alert')).toContainText('No pudimos verificar el captcha')
    await expect(page.getByRole('button', { name: 'Reintentar' })).toBeVisible()
    const response = await page.request.get('/api/auth/check/')
    expect(response.status()).toBe(401)
  })

  test('blocks submission when a solved challenge expires', {
    tag: [...ADMIN_LOGIN, '@outcome:error', '@role:admin'],
  }, async ({ page }, testInfo) => {
    await mockCaptchaProvider(page, testInfo.testId)
    await openLogin(page)

    await page.getByRole('checkbox', { name: 'No soy un robot (prueba)' }).check()
    await page.getByRole('button', { name: 'Expirar verificación (prueba)' }).click()

    await expect(page.getByRole('status')).toContainText('El captcha expiró')
    await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toBeDisabled()
  })
})
