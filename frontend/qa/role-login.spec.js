import { expect } from '@playwright/test'
import { readFileSync, statSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { roleFixture, test } from './role-login.js'
import { openRoleSession } from './role-login-session.js'
import { openDocumentHistory, openRequests } from './role-session-actions.js'

const root = process.env.FAKE_DATA_ROOT
const { recipe, baseline } = JSON.parse(readFileSync(join(root, 'qa-manifest.json'), 'utf8'))
const actors = baseline.actors
const origin = process.env.QA_ROLE_ORIGIN
const common = { origin, 'expected-sha': process.env.QA_ROLE_SHA }
const alternateActorRejection = {
  b04: 'otro contexto',
  staff: 'no pertenece al perfil preparado',
  su: 'otro contexto',
}

function issue(caseKey, actor, route, input = {}) {
  const options = { ...common, case: caseKey, actor, route, ...input }
  return { options, issued: roleFixture('issue', options) }
}

async function evaluateRequest(page, projectId, ticketId) {
  return page.evaluate(async ({ projectId, ticketId }) => {
    const url = '/api/accounts/projects/' + projectId + '/change-requests/' + ticketId + '/evaluate/'
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        Authorization: 'Bearer ' + localStorage.getItem('platform_access_token'),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ status: 'evaluating', expected_version: 0 }),
    })
    return response.status
  }, { projectId, ticketId })
}

test('Plataforma authenticates two actors and isolates the change-request role', async ({ roleLogin }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 actors and workspace')
  const route = '/es-co' + baseline.route
  const { options: adminOptions } = issue('b04-team', actors[0].key, route)
  const { options: clientOptions } = issue('b04-client', actors[1].key, route)
  const projectId = baseline.project.id
  const ticketId = baseline.tickets.pending.id

  const team = await roleLogin(adminOptions)
  await expect(team.page.getByRole('heading', { name: 'Solicitudes de cambio' })).toBeVisible()
  expect(team.fixture.permissions.evaluate_requests).toBe(true)
  expect(await evaluateRequest(team.page, projectId, ticketId)).toBe(200)

  const client = await roleLogin(clientOptions)
  expect(team.page.isClosed()).toBe(true)
  await expect(client.page.getByRole('heading', { name: 'Solicitudes de cambio' })).toBeVisible()
  expect(client.fixture.actor.role).toBe('client')
  expect(await evaluateRequest(client.page, projectId, ticketId)).toBe(403)
})

test('Panel authenticates with the real session and keeps staff outside accounting', async ({ roleLogin }) => {
  test.skip(recipe.profile !== 'su', 'Requires the Panel actors')
  const route = '/es-co/panel/documents?by=project'
  const { options: ownerOptions } = issue('panel-owner', actors[0].key, route)
  const { options: staffOptions } = issue('panel-staff', actors[1].key, route)
  const incomeUrl = origin + '/api/accounting/incomes/'

  const owner = await roleLogin(ownerOptions)
  expect(owner.fixture.permissions.company_accounting).toBe(true)
  expect((await owner.page.request.get(incomeUrl)).status()).toBe(200)

  const staff = await roleLogin(staffOptions)
  expect(owner.page.isClosed()).toBe(true)
  expect(staff.fixture.actor.key).toBe(actors[1].key)
  expect((await staff.page.request.get(incomeUrl)).status()).toBe(403)
})


test('the assigned login context stays anonymous until the ordinary form is submitted', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 owner and team')
  const actor = actors[0]
  const { options } = issue('b04-ordinary-form', actor.key, '/es-co/platform/login', {
    mode: 'login', 'project-id': baseline.project.id,
  })
  const session = await openRoleSession(browser, options, { openLoginForm: true })
  try {
    await expect(session.page.locator('#platform-password')).toHaveValue('')
    expect(await session.check()).toMatchObject({ authenticated: false, route: '/es-co/platform/login' })

    await session.submitLogin()

    expect(await session.check()).toMatchObject({
      authenticated: true, actor: { id: actor.id, role: 'admin' },
    })
    expect(await openRequests(session)).toEqual({ section: 'Solicitudes de cambio' })
    await expect(session.page).toHaveURL(origin + '/es-co' + baseline.route)
  } finally {
    await session.context.close()
  }
})

test('staff continues on the assigned document while a second context stays anonymous', async ({ browser }) => {
  test.skip(recipe.profile !== 'staff', 'Requires the staff document corpus')
  const actor = actors[0]
  const document = baseline.documents.history
  const latest = baseline.history.comparison.at(-1)
  const route = '/es-co/panel/documents/' + document.id + '/edit'
  const { options } = issue('staff-assigned-document', actor.key, route)
  const session = await openRoleSession(browser, options)
  const anonymous = await browser.newContext()
  try {
    const rejected = await anonymous.request.get(origin + '/api/auth/check/')
    expect(rejected.ok()).toBe(false)
    await expect(session.page.getByTestId('doc-editor-title')).toHaveText(document.title)
    expect(await openDocumentHistory(session)).toEqual({ section: 'Historial' })
    await expect(session.page.getByRole('checkbox', { name: 'Seleccionar versión ' + latest.number })).toBeVisible()

    expect(await session.check()).toMatchObject({
      authenticated: true, actor: { key: actor.key, staff: true, superuser: false }, route,
    })
  } finally {
    await anonymous.close()
    await session.context.close()
  }
})

test('rejects a private reference reused for another origin, route or actor', async ({ roleLogin }) => {
  const route = recipe.profile === 'b04' ? '/es-co' + baseline.route : '/es-co/panel/documents'
  const { options } = issue('same-context-only', actors[0].key, route)
  const differentRoute = recipe.profile === 'b04' ? '/es-co/platform/projects' : '/es-co/panel'
  const reference = join(root, 'private', 'role-login-same-context-only.json')

  expect(statSync(reference).mode & 0o777).toBe(0o600)
  await expect(roleLogin({ ...options, origin: 'http://127.0.0.1:9' })).rejects.toThrow('otro contexto')
  await expect(roleLogin({ ...options, route: differentRoute })).rejects.toThrow('otro contexto')
  await expect(roleLogin({ ...options, actor: actors[1].key })).rejects.toThrow(alternateActorRejection[recipe.profile])
  if (recipe.profile === 'b04') {
    expect(() => roleFixture('issue', {
      ...options, case: 'foreign-project', 'project-id': baseline.project.id + 1,
    })).toThrow('proyecto solicitado no coincide con la ruta')
  }
})

test('the origin probe can recover a temporarily unavailable QA proxy', async ({ roleLogin }) => {
  const entry = recipe.profile === 'b04' ? '/es-co/platform/login' : '/es-co/panel/login'
  const { issued } = issue('probe-runtime-copy', actors[0].key, entry, { mode: 'login' })
  let probes = 0
  const proxy = createServer((_request, response) => {
    probes += 1
    if (probes === 1) {
      response.writeHead(503)
      response.end()
      return
    }
    response.writeHead(200, { 'Content-Type': 'application/json' })
    response.end(JSON.stringify(issued.copy))
  })
  await new Promise((resolve) => proxy.listen(0, '127.0.0.1', resolve))
  try {
    const retryOrigin = 'http://127.0.0.1:' + proxy.address().port
    const { options } = issue('temporary-proxy', actors[0].key, entry, { mode: 'login', origin: retryOrigin })

    const result = await roleLogin(options)

    expect(result).toMatchObject({ fixture: { mode: 'login', copy: issued.copy } })
    expect(probes).toBe(2)
  } finally {
    await new Promise((resolve) => proxy.close(resolve))
  }
})


test('a matching origin must serve the prepared QA copy', async ({ roleLogin }) => {
  let probes = 0
  const server = createServer((_request, response) => {
    probes += 1
    response.writeHead(200, { 'Content-Type': 'application/json' })
    response.end(JSON.stringify({ id: 'another-copy', sha: common['expected-sha'] }))
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  try {
    const foreignOrigin = 'http://127.0.0.1:' + server.address().port
    const route = recipe.profile === 'b04' ? '/es-co' + baseline.route : '/es-co/panel/documents'
    const { options } = issue('wrong-served-copy', actors[0].key, route, { origin: foreignOrigin })
    await expect(roleLogin(options)).rejects.toThrow('origen no sirve la copia QA DEV')
    expect(probes).toBe(1)
  } finally {
    await new Promise((resolve) => server.close(resolve))
  }
})

test('an expired reference is refused before opening a browser session', async ({ roleLogin }) => {
  const route = recipe.profile === 'b04' ? '/es-co' + baseline.route : '/es-co/panel/documents'
  const { options, issued } = issue('expires', actors[0].key, route, { ttl: 1 })
  const untilExpired = Math.max(0, issued.expires_at * 1000 - Date.now())
  await delay(untilExpired)
  await expect(roleLogin(options)).rejects.toThrow('referencia de ingreso venció')
})

test('login, first access and recovery deliver only the precondition', async ({ roleLogin }) => {
  const route = recipe.profile === 'b04' ? '/es-co/platform/login' : '/es-co/panel/login'
  const pending = 'qa-pending@example.test'
  for (const [mode, actor, entry] of [
    ['login', actors[0].key, route],
    ['register', pending, '/es-co/platform/login'],
    ['recover', actors[0].key, '/es-co/platform/forgot-password'],
  ]) {
    const { options } = issue('precondition-' + mode, actor, entry, { mode })
    const result = await roleLogin(options)
    expect(result.fixture).toMatchObject({ mode, route: entry, actor: { key: actor } })
    expect(Object.keys(result)).toEqual(['fixture'])
  }
})
