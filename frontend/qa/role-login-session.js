import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { closeSync, constants, fstatSync, openSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { waitForNuxtApp } from '../e2e/helpers/navigation.js'

export class RoleSessionError extends Error {}

const backendDir = fileURLToPath(new URL('../../backend/', import.meta.url))
const localePrefix = /^\/(?:es-co|en-us)(?=\/)/
const fixtureOptions = new Set([
  'expected-sha', 'case', 'actor', 'origin', 'route', 'mode', 'project-id', 'workspace-id', 'ttl',
])

function fixtureArguments(options) {
  return Object.entries(options).flatMap(([key, value]) => {
    if (!fixtureOptions.has(key)) throw new RoleSessionError('Opción de fixture desconocida.')
    return value === undefined ? [] : ['--' + key, String(value)]
  })
}

function qaResult(command, args) {
  let output
  try {
    output = execFileSync(process.env.QA_ROLE_PYTHON || 'python3', [
      'manage.py', command, '--settings=projectapp.settings_fake_data', ...args,
    ], {
      cwd: backendDir, encoding: 'utf8', timeout: 30_000, stdio: ['ignore', 'pipe', 'pipe'],
    })
  } catch (error) {
    const known = String(error.stderr || '').match(/^CommandError: ([^\r\n]+)$/m)
    throw new RoleSessionError(known?.[1] || 'No se pudo verificar la referencia de ingreso en QA DEV.')
  }
  return JSON.parse(output)
}

export function roleFixture(action, options) {
  return qaResult('qa_login_fixture', [action, ...fixtureArguments(options)])
}

export function bindAdmission(reference, { attempt, browser, instance, capabilities = [], prepareProofSha256 }) {
  if (![attempt, browser, instance].every((value) => typeof value === 'string' && value)) {
    throw new RoleSessionError('Indica el intento, la referencia y la instancia del navegador titular.')
  }
  const flags = ['--attempt', attempt, '--browser', browser, '--browser-instance', instance,
    ...capabilities.flatMap((capability) => ['--require', capability])]
  if (prepareProofSha256) flags.push('--prepare-proof-sha256', prepareProofSha256)
  return qaResult('bind_qa_admission', [...fixtureArguments(reference), ...flags])
}

function actorPassword(fixture) {
  const path = join(process.env.FAKE_DATA_ROOT, 'private', fixture.profile + '-access.json')
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  try {
    const stat = fstatSync(fd)
    if (!stat.isFile() || stat.uid !== process.getuid() || (stat.mode & 0o777) !== 0o600) {
      throw new RoleSessionError('El acceso del actor requiere el archivo privado del corpus.')
    }
    const password = JSON.parse(readFileSync(fd, 'utf8'))[fixture.actor.key]
    if (typeof password !== 'string' || !password) throw new RoleSessionError('Falta el acceso del actor ficticio.')
    return password
  } finally {
    closeSync(fd)
  }
}

function checkExpiry(fixture) {
  if (Date.now() >= fixture.expires_at * 1000) throw new RoleSessionError('La referencia de ingreso venció.')
}

const unavailableProxyStatuses = new Set([502, 503, 504])

async function probeOrigin(url, timeout) {
  let response
  try {
    response = await fetch(url, {
      redirect: 'manual', signal: AbortSignal.timeout(timeout), cache: 'no-store',
    })
  } catch {
    return undefined
  }
  if (unavailableProxyStatuses.has(response.status)) return undefined
  if (!response.ok) {
    throw new RoleSessionError('El origen no sirve la copia QA DEV de la referencia.')
  }

  try {
    return await response.json()
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new RoleSessionError('El origen no sirve la copia QA DEV de la referencia.')
    }
    return undefined
  }
}

async function verifyOrigin(fixture) {
  const url = new URL('/api/qa-role-context/', fixture.origin)
  for (let attempt = 0; attempt < 3; attempt++) {
    checkExpiry(fixture)
    const timeout = Math.max(1, Math.min(5_000, fixture.expires_at * 1_000 - Date.now()))
    const identity = await probeOrigin(url, timeout)
    checkExpiry(fixture)
    if (identity !== undefined) {
      if (identity?.id !== fixture.copy.id || identity?.sha !== fixture.copy.sha) {
        throw new RoleSessionError('El origen no sirve la copia QA DEV de la referencia.')
      }
      return
    }
    if (attempt < 2) await delay(400)
  }
  throw new RoleSessionError('No se pudo acreditar la copia QA DEV en el origen solicitado.')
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
  await page.getByText('Entrar con contraseña', { exact: true }).click()
  await page.waitForURL((url) => url.origin === fixture.origin && url.pathname === '/admin/login/')
  await page.locator('input[name="username"]').fill(fixture.actor.key)
  checkExpiry(fixture)
  await page.locator('input[name="password"]').fill(actorPassword(fixture))
  checkExpiry(fixture)
  await Promise.all([
    page.waitForURL((url) => url.origin === fixture.origin && url.pathname !== '/admin/login/'),
    page.locator('form#login-form [type="submit"]').click(),
  ])
}

async function loginPlatform(page, fixture) {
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
    throw new RoleSessionError('La sesión de Plataforma no corresponde al actor de la referencia.')
  }
}

async function readActor(page, fixture) {
  if (fixture.surface === 'panel') {
    const response = await page.request.get(new URL('/api/auth/check/', fixture.origin).href, {
      maxRedirects: 0,
    })
    if ([401, 403].includes(response.status())) return null
    const { user } = await response.json()
    if (!response.ok() || user?.username !== fixture.actor.key || user.is_staff !== true
        || user.is_superuser !== fixture.permissions.company_accounting) {
      throw new RoleSessionError('La sesión de Panel no corresponde al actor de la referencia.')
    }
    return { ...fixture.actor, staff: user.is_staff, superuser: user.is_superuser }
  }

  const user = await page.evaluate(async () => {
    const access = localStorage.getItem('platform_access_token')
    const headers = access ? { Authorization: 'Bearer ' + access } : undefined
    const response = await fetch('/api/accounts/me/', { headers, redirect: 'error', cache: 'no-store' })
    if ([401, 403].includes(response.status)) return null
    if (!response.ok) throw new Error('No se pudo consultar el actor de Plataforma.')
    const { user_id, role } = await response.json()
    return { id: user_id, role }
  })
  if (!user) return null
  if (user.id !== fixture.actor.id || user.role !== fixture.actor.role) {
    throw new RoleSessionError('La sesión de Plataforma no corresponde al actor de la referencia.')
  }
  return { ...fixture.actor, ...user }
}

async function authenticate(page, fixture, target) {
  try {
    const entry = new URL(page.url())
    const login = fixture.surface === 'panel' ? loginPanel : loginPlatform
    await login(page, fixture)
    if (target) {
      await page.waitForURL((url) => matchesRoute(url, target), { waitUntil: 'domcontentloaded' })
      await waitForNuxtApp(page)
    } else if (fixture.surface === 'platform') {
      await page.waitForURL((url) => url.origin === fixture.origin && !matchesRoute(url, entry))
      await waitForNuxtApp(page)
    }
    checkExpiry(fixture)
    const destination = new URL(page.url())
    if (destination.origin !== fixture.origin) {
      throw new RoleSessionError('La aplicación redirigió el ingreso fuera del origen de la copia.')
    }
    const actor = await readActor(page, fixture)
    if (!actor) {
      throw new RoleSessionError('El formulario no abrió la sesión del actor ficticio.')
    }
    if (target && !matchesRoute(destination, target)) {
      throw new RoleSessionError('El actor esperado quedó en una vista o filtros distintos de la referencia. Ruta: ' + destination.pathname)
    }
  } catch (error) {
    if (error instanceof RoleSessionError) throw error
    checkExpiry(fixture)
    throw new RoleSessionError('El flujo ordinario de ingreso no abrió la sesión del actor ficticio.')
  }
}

export async function openRoleSession(browser, options, { openLoginForm = false, previousContext } = {}) {
  const fixture = roleFixture('resolve', options)
  await verifyOrigin(fixture)
  checkExpiry(fixture)
  await previousContext?.close()
  if (fixture.mode !== 'prepare' && !openLoginForm) {
    return { fixture }
  }

  const target = new URL(fixture.route, fixture.origin)
  const entry = fixture.mode === 'prepare' ? new URL('/es-co/' + fixture.surface + '/login', fixture.origin) : target
  if (fixture.mode === 'prepare') {
    entry.searchParams.set(fixture.surface === 'panel' ? 'next' : 'redirect', fixture.route)
  }

  const context = await browser.newContext({ serviceWorkers: 'block' })
  const browserInstance = randomUUID()
  try {
    await context.addInitScript((instance) => {
      Object.defineProperty(globalThis, '__projectappQaBrowserInstance', { value: instance })
    }, browserInstance)
    await context.route('**/*', (route) => (
      new URL(route.request().url()).origin === fixture.origin ? route.continue() : route.abort()
    ))
    const page = await context.newPage()
    await Promise.all([
      // The panel entry asks for its configuration on load, and that answer sets the CSRF cookie. If the
      // page is left before it arrives, it replaces the cookie of the password form, which is then refused.
      fixture.surface === 'panel' && page.waitForResponse((response) => (
        new URL(response.url()).pathname === '/api/auth/config/'
      ), { timeout: 75_000 }),
      page.goto(entry.href, { waitUntil: 'domcontentloaded' }),
    ])
    if (fixture.mode === 'prepare') {
      await authenticate(page, fixture, target)
    } else {
      await waitForNuxtApp(page)
      if (!matchesRoute(new URL(page.url()), entry) || await readActor(page, fixture)) {
        throw new RoleSessionError('El ingreso de QA debe comenzar en el formulario anónimo de la referencia.')
      }
    }

    return {
      fixture, context, page, browserInstance,
      async submitLogin() {
        if (fixture.mode !== 'login' || !matchesRoute(new URL(page.url()), entry)) {
          throw new RoleSessionError('La referencia debe estar en su formulario ordinario de ingreso.')
        }
        checkExpiry(fixture)
        await verifyOrigin(fixture)
        if (await readActor(page, fixture)) {
          throw new RoleSessionError('El formulario ya tiene un actor autenticado.')
        }
        await authenticate(page, fixture)
      },
      async check() {
        const url = new URL(page.url())
        if (url.origin !== fixture.origin) {
          throw new RoleSessionError('La página ya no pertenece al origen de su referencia.')
        }
        const actor = await readActor(page, fixture)
        return { authenticated: Boolean(actor), actor, route: url.pathname, title: await page.title() }
      },
    }
  } catch (error) {
    await context.close()
    if (error instanceof RoleSessionError) throw error
    throw new RoleSessionError('No se pudo abrir la vista de la referencia en su copia QA DEV.')
  }
}
