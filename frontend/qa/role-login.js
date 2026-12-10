import { test as base } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { closeSync, constants, fstatSync, openSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { waitForNuxtApp } from '../e2e/helpers/navigation.js'

const backendDir = fileURLToPath(new URL('../../backend/', import.meta.url))
const localePrefix = /^\/(?:es-co|en-us)(?=\/)/
const fixtureOptions = new Set([
  'expected-sha', 'case', 'actor', 'origin', 'route', 'mode', 'project-id', 'workspace-id', 'ttl',
])

export function roleFixture(action, options) {
  const args = ['manage.py', 'qa_login_fixture', action, '--settings=projectapp.settings_fake_data']
  for (const [key, value] of Object.entries(options)) {
    if (!fixtureOptions.has(key)) throw new Error('Opción de fixture desconocida.')
    if (value !== undefined) args.push('--' + key, String(value))
  }
  let output
  try {
    output = execFileSync(process.env.QA_ROLE_PYTHON || 'python3', args, {
      cwd: backendDir, encoding: 'utf8', timeout: 30_000, stdio: ['ignore', 'pipe', 'pipe'],
    })
  } catch (error) {
    const known = String(error.stderr || '').match(/^CommandError: ([^\r\n]+)$/m)
    throw new Error(known?.[1] || 'No se pudo verificar la referencia de ingreso en QA DEV.')
  }
  return JSON.parse(output)
}

function actorPassword(fixture) {
  const path = join(process.env.FAKE_DATA_ROOT, 'private', fixture.profile + '-access.json')
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  try {
    const stat = fstatSync(fd)
    if (!stat.isFile() || stat.uid !== process.getuid() || (stat.mode & 0o777) !== 0o600) {
      throw new Error('El acceso del actor requiere el archivo privado del corpus.')
    }
    const password = JSON.parse(readFileSync(fd, 'utf8'))[fixture.actor.key]
    if (typeof password !== 'string' || !password) throw new Error('Falta el acceso del actor ficticio.')
    return password
  } finally {
    closeSync(fd)
  }
}

function checkExpiry(fixture) {
  if (Date.now() >= fixture.expires_at * 1000) throw new Error('La referencia de ingreso venció.')
}

async function verifyOrigin(fixture) {
  let identity
  try {
    const response = await fetch(new URL('/api/qa-role-context/', fixture.origin), {
      redirect: 'error', signal: AbortSignal.timeout(5_000), cache: 'no-store',
    })
    if (response.ok) identity = await response.json()
  } catch {
    throw new Error('No se pudo acreditar la copia QA DEV en el origen solicitado.')
  }
  if (identity?.id !== fixture.copy.id || identity?.sha !== fixture.copy.sha) {
    throw new Error('El origen no sirve la copia QA DEV de la referencia.')
  }
}

function matchesRoute(actual, expected) {
  const path = localePrefix.test(expected.pathname)
    ? actual.pathname
    : actual.pathname.replace(localePrefix, '')
  return actual.origin === expected.origin
    && path.replace(/\/$/, '') === expected.pathname.replace(/\/$/, '')
    && actual.search === expected.search
}

async function loginPanel(page, fixture) {
  const login = new URL('/es-co/panel/login', fixture.origin)
  login.searchParams.set('next', fixture.route)
  await page.goto(login.href, { waitUntil: 'domcontentloaded' })
  await page.getByText('Entrar con contraseña', { exact: true }).click()
  await page.waitForURL((url) => url.origin === fixture.origin && url.pathname === '/admin/login/')
  await page.locator('input[name="username"]').fill(fixture.actor.key)
  checkExpiry(fixture)
  await page.locator('input[name="password"]').fill(actorPassword(fixture))
  checkExpiry(fixture)
  await page.locator('form#login-form [type="submit"]').click()
  const target = new URL(fixture.route, fixture.origin)
  await page.waitForURL((url) => matchesRoute(url, target), { waitUntil: 'domcontentloaded' })
  const response = await page.request.get(new URL('/api/auth/check/', fixture.origin).href)
  const { user } = await response.json()
  if (!response.ok() || user?.username !== fixture.actor.key
      || user.is_superuser !== fixture.permissions.company_accounting) {
    throw new Error('La sesión de Panel no corresponde al actor de la referencia.')
  }
}

async function loginPlatform(page, fixture) {
  const login = new URL('/es-co/platform/login', fixture.origin)
  login.searchParams.set('redirect', fixture.route)
  await page.goto(login.href, { waitUntil: 'domcontentloaded' })
  await page.locator('#platform-email').fill(fixture.actor.key)
  checkExpiry(fixture)
  await page.locator('#platform-password').fill(actorPassword(fixture))
  checkExpiry(fixture)
  const [response] = await Promise.all([
    page.waitForResponse((candidate) => {
      const url = new URL(candidate.url())
      return url.origin === fixture.origin && url.pathname === '/api/accounts/login/'
        && candidate.request().method() === 'POST'
    }),
    page.locator('#platform-login form').getByRole('button', { name: 'Iniciar sesión' }).click(),
  ])
  const { user } = await response.json()
  if (!response.ok() || user?.user_id !== fixture.actor.id || user?.role !== fixture.actor.role) {
    throw new Error('La sesión de Plataforma no corresponde al actor de la referencia.')
  }
  const target = new URL(fixture.route, fixture.origin)
  await page.waitForURL((url) => matchesRoute(url, target), { waitUntil: 'domcontentloaded' })
}

export const test = base.extend({
  roleLogin: async ({ browser }, use, testInfo) => {
    const { trace, screenshot, video } = testInfo.project.use
    if ([trace, screenshot, video].some((setting) => setting && setting !== 'off')) {
      throw new Error('Usa la configuración sin capturas ni trazas de los fixtures de acceso.')
    }
    let active
    try {
      await use(async (options) => {
        const fixture = roleFixture('resolve', options)
        await verifyOrigin(fixture)
        checkExpiry(fixture)
        if (fixture.mode !== 'prepare') {
          await active?.close()
          active = null
          return { fixture }
        }
        await active?.close()
        const context = await browser.newContext({ serviceWorkers: 'block' })
        active = context
        const page = await context.newPage()
        await context.route('**/*', (route) => (
          new URL(route.request().url()).origin === fixture.origin ? route.continue() : route.abort()
        ))
        try {
          const login = fixture.surface === 'panel' ? loginPanel : loginPlatform
          await login(page, fixture)
          await waitForNuxtApp(page)
          if (!matchesRoute(new URL(page.url()), new URL(fixture.route, fixture.origin))) {
            throw new Error('La aplicación redirigió al actor a otra vista.')
          }
          checkExpiry(fixture)
        } catch {
          await context.close()
          checkExpiry(fixture)
          throw new Error('El flujo de ingreso no abrió la ruta del actor ficticio.')
        }
        return { fixture, page }
      })
    } finally {
      await active?.close()
    }
  },
})
