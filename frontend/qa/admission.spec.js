import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'
import { validateDeliveryPreflight } from './admission-receipts.js'
import { bindAdmission, openRoleSession, roleFixture } from './role-login-session.js'

const origin = process.env.QA_ROLE_ORIGIN
const sha = process.env.QA_ROLE_SHA
const { recipe, baseline } = JSON.parse(readFileSync(join(process.env.FAKE_DATA_ROOT, 'qa-manifest.json'), 'utf8'))

function reference(caseId, actor, route, mode = 'prepare') {
  const options = { case: caseId, actor, route, mode, origin, 'expected-sha': sha }
  roleFixture('issue', options)
  return options
}

async function inspect(session, assignment) {
  return session.page.evaluate(async (input) => {
    const { inspectAdmission } = await import('/__qa/admission/client.js')
    return inspectAdmission(input, window)
  }, assignment)
}

test('prepared B04 browsers keep their role when the other actor signs in', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires both B04 Platform actors.')
  const roles = [
    { name: 'equipo', actor: baseline.actors[0], role: 'admin', mayEvaluate: true, capabilities: [] },
    { name: 'cliente', actor: baseline.actors[1], role: 'client', mayEvaluate: false, capabilities: ['file_select', 'download'] },
  ]
  const contexts = await Promise.all(roles.map(() => browser.newContext({ serviceWorkers: 'block' })))
  const prepared = []
  const releaseConfigurations = []
  try {
    for (const [index, role] of roles.entries()) {
      const context = contexts[index]
      const configuration = new Promise((resolve) => releaseConfigurations.push(resolve))
      let configRequests = 0
      await context.route('**/api/auth/config/', async (request) => {
        configRequests += 1
        await configuration
        await request.continue()
      })
      const probe = await context.newPage()
      await probe.goto(origin + '/__qa/admission')
      const browserInstance = probe.locator('#qa-browser-instance')
      const prepareProof = probe.locator('#qa-prepare-proof')
      await expect(browserInstance).toHaveText(/^[a-f0-9-]{36}$/)
      await expect(prepareProof).toHaveText(/^[a-f0-9]{64}$/)
      const anonymous = await probe.request.get(origin + '/api/qa-admission-actor/?surface=platform')
      expect(await anonymous.json()).toEqual({ authenticated: false })

      const options = reference('prepared-b04-' + role.name, role.actor.key, '/es-co' + baseline.route)
      const assignment = bindAdmission(options, {
        attempt: 'prepared-b04', browser: 'titular-' + role.name,
        instance: await browserInstance.textContent(), prepareProofSha256: await prepareProof.textContent(),
        capabilities: role.capabilities,
      })
      expect(assignment.prepare_session).toBe(true)
      await probe.getByLabel('Asignación del intento').fill(JSON.stringify(assignment))
      const popup = probe.waitForEvent('popup')
      const exchange = context.waitForEvent('response', {
        predicate: (response) => new URL(response.url()).pathname === '/api/qa-role-session/prepare/',
      })
      await probe.getByRole('button', { name: 'Preparar sesión' }).click()
      const page = await popup
      await expect.poll(() => configRequests, { timeout: 90_000 }).toBe(1)
      await expect(page.locator('#platform-email')).toBeVisible()
      releaseConfigurations[index]()
      await expect(probe.locator('#qa-result')).toContainText('Sesión preparada.', { timeout: 100_000 })
      expect(configRequests).toBe(1)
      const session = await exchange
      expect(session.status()).toBe(200)
      await expect(page).toHaveURL(origin + assignment.route)
      await expect(page.getByRole('heading', { name: 'Solicitudes de cambio' })).toBeVisible()

      const request = session.request()
      const retry = await context.request.post(session.url(), {
        data: request.postDataJSON(),
        headers: { Origin: origin, 'X-CSRFToken': await request.headerValue('x-csrftoken') },
      })
      expect(retry.status()).toBe(403)
      prepared.push({ assignment, page, probe, role })
    }

    expect(new Set(prepared.map(({ assignment }) => assignment.browser_instance)).size).toBe(2)
    expect(new Set(prepared.map(({ assignment }) => assignment.copy_id)).size).toBe(1)
    for (const { assignment, page, probe, role } of prepared) {
      await page.reload()
      await expect(page).toHaveURL(origin + assignment.route)
      await expect(page.getByRole('heading', { name: 'Solicitudes de cambio' })).toBeVisible()
      const check = probe.getByRole('button', { name: 'Comprobar admisión' })
      const output = probe.locator('#qa-result')
      if (role.capabilities.length) {
        await check.click()
        await expect(output).toContainText('capacidad_del_navegador_pendiente')
        const download = probe.waitForEvent('download')
        await probe.getByRole('link', { name: 'Descargar comprobante de prueba' }).click()
        await probe.getByLabel('Seleccionar archivo de prueba').setInputFiles(await (await download).path())
        await expect(probe.locator('#qa-file-state')).toHaveText('Descarga y selección verificadas.')
      }
      await check.click()
      await expect(output).toContainText('ADMITIDO')
      const receipt = JSON.parse(await output.textContent())
      expect(receipt.observed.scope.workspace_id).toBeGreaterThan(0)
      expect(receipt).toMatchObject({
        status: 'ADMITIDO', observed: {
          browser_instance: assignment.browser_instance,
          authenticated: true, frontend_sha: sha, api_sha: sha,
          actor: { id: role.actor.id, role: role.role },
          route: new URL(assignment.route, origin).pathname,
          scope: { project_id: baseline.project.id, workspace_id: assignment.scope.workspace_id },
          permissions: { evaluate_requests: role.mayEvaluate },
        },
        capabilities: Object.fromEntries(role.capabilities.map((capability) => [capability, 'COMPROBADO'])),
      })
    }
  } finally {
    for (const release of releaseConfigurations) release()
    await Promise.all(contexts.map((context) => context.close()))
  }
})

test('the titular browser verifies the synthetic download by selecting its bytes', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 Platform project.')
  const options = reference('admission-files', baseline.actors[1].key, '/es-co' + baseline.route)
  const session = await openRoleSession(browser, options)
  try {
    const probe = await session.context.newPage()
    await probe.goto(origin + '/__qa/admission')
    const instanceOutput = probe.locator('#qa-browser-instance')
    await expect(instanceOutput).toHaveText(/^[a-f0-9-]{36}$/)
    const instance = await instanceOutput.textContent()
    const browserBinding = { browser: 'b04-titular', instance, capabilities: ['file_select', 'download'] }
    const assignment = bindAdmission(options, { ...browserBinding, attempt: 'files-first' })
    await probe.getByLabel('Asignación del intento').fill(JSON.stringify(assignment))
    const viewOpened = probe.waitForEvent('popup')
    await probe.getByRole('button', { name: 'Abrir vista del caso' }).click()
    const casePage = await viewOpened
    await expect(casePage.getByRole('heading', { name: 'Solicitudes de cambio' })).toBeVisible()
    const output = probe.locator('#qa-result')
    const check = probe.getByRole('button', { name: 'Comprobar admisión' })
    await check.click()
    await expect(output).toContainText('capacidad_del_navegador_pendiente')

    const selected = probe.waitForEvent('filechooser')
    await probe.getByLabel('Seleccionar archivo de prueba').click()
    await (await selected).setFiles({
      name: 'select-check.txt', mimeType: 'text/plain', buffer: Buffer.from('ProjectApp QA preflight\n'),
    })
    await expect(probe.locator('#qa-file-state')).toHaveText('Selección verificada.')

    const requestedDownload = probe.waitForEvent('download')
    await probe.getByRole('link', { name: 'Descargar comprobante de prueba' }).click()
    const file = await requestedDownload
    const downloadPath = await file.path()
    expect(readFileSync(downloadPath, 'utf8')).toMatch(/^ProjectApp QA preflight\n[a-f0-9-]{36}\n$/)
    await probe.getByLabel('Seleccionar archivo de prueba').setInputFiles(downloadPath)
    await expect(probe.locator('#qa-file-state')).toHaveText('Descarga y selección verificadas.')
    await check.click()
    await expect(output).toContainText('ADMITIDO')
    const proof = JSON.parse(await output.textContent())
    expect(proof).toMatchObject({
      status: 'ADMITIDO', attempt_id: 'files-first', observed: {
        frontend_sha: sha, api_sha: sha, actor: { id: baseline.actors[1].id, role: 'client' },
        scope: { project_id: baseline.project.id },
      },
      capabilities: { file_select: 'COMPROBADO', download: 'COMPROBADO' },
    })

    const [nuxt, django] = await Promise.all([
      probe.request.get(origin + '/__qa/admission/identity').then(response => response.json()),
      probe.request.get(origin + '/api/qa-admission-runtime/').then(response => response.json()),
    ])
    const delivery = { receipt: proof, binding: assignment, runtime: { nuxt, django }, not_before: proof.observed_at_utc }
    expect(validateDeliveryPreflight(delivery).valid).toBe(true)

    // Keep a file selection from the first attempt in flight while assigning the next.
    await probe.evaluate(() => {
      const original = File.prototype.text
      window.qaOriginalFileText = original
      File.prototype.text = function () {
        const bytes = original.call(this)
        return new Promise((resolve) => { window.qaCompleteOldSelection = async () => resolve(await bytes) })
      }
    })
    await probe.getByLabel('Seleccionar archivo de prueba').setInputFiles({
      name: 'selection-in-progress.txt', mimeType: 'text/plain', buffer: readFileSync(downloadPath),
    })
    await expect.poll(() => probe.evaluate(() => typeof window.qaCompleteOldSelection)).toBe('function')

    const next = bindAdmission(options, { ...browserBinding, attempt: 'files-second' })
    expect(validateDeliveryPreflight({ ...delivery, binding: next }).valid).toBe(false)
    await probe.getByLabel('Asignación del intento').fill(JSON.stringify(next))
    const nextViewOpened = probe.waitForEvent('popup')
    await probe.getByRole('button', { name: 'Abrir vista del caso' }).click()
    const nextPage = await nextViewOpened
    await expect(nextPage.getByRole('heading', { name: 'Solicitudes de cambio' })).toBeVisible()
    await probe.evaluate(async () => {
      File.prototype.text = window.qaOriginalFileText
      await window.qaCompleteOldSelection()
    })
    await check.click()
    await expect(output).toContainText('capacidad_del_navegador_pendiente')
    expect(JSON.parse(await output.textContent())).toMatchObject({
      attempt_id: 'files-second', status: 'BLOQUEADO',
      capabilities: { file_select: 'PENDIENTE', download: 'PENDIENTE' },
    })

    await probe.getByLabel('Seleccionar archivo de prueba').setInputFiles(downloadPath)
    await expect(probe.locator('#qa-file-state')).toHaveText('Usa el archivo de prueba de este intento.')
    const newDownload = probe.waitForEvent('download')
    await probe.getByRole('link', { name: 'Descargar comprobante de prueba' }).click()
    const newPath = await (await newDownload).path()
    expect(readFileSync(newPath, 'utf8')).not.toBe(readFileSync(downloadPath, 'utf8'))
    await probe.getByLabel('Seleccionar archivo de prueba').setInputFiles(newPath)
    await expect(probe.locator('#qa-file-state')).toHaveText('Descarga y selección verificadas.')
    await check.click()
    await expect(output).toContainText('ADMITIDO')
    expect(JSON.parse(await output.textContent())).toMatchObject({ attempt_id: 'files-second', status: 'ADMITIDO' })
  } finally {
    await session.context.close()
  }
})

test('a stale Nuxt response blocks the cut even when Django serves the expected commit', async ({ browser }) => {
  test.skip(recipe.profile !== 'staff', 'Uses the ordinary Panel staff route.')
  const options = reference('admission-stale-nuxt', baseline.actors[0].key, '/es-co/panel/documents?by=project')
  const session = await openRoleSession(browser, options)
  try {
    const assignment = bindAdmission(options, { attempt: 'staff-1', browser: 'staff-context', instance: session.browserInstance })
    const identity = '**/__qa/admission/identity'
    const initial = await inspect(session, assignment)
    expect(initial).toMatchObject({ status: 'ADMITIDO', observed: { frontend_sha: sha, api_sha: sha } })

    const staleSha = sha === 'a'.repeat(40) ? 'b'.repeat(40) : 'a'.repeat(40)
    await session.page.route(identity, async (route) => {
      const response = await route.fetch()
      await route.fulfill({ response, json: { ...await response.json(), sha: staleSha } })
    })
    expect(await inspect(session, assignment)).toMatchObject({
      status: 'BLOQUEADO', reason: 'sha_nuxt_distinto', observed: { frontend_sha: staleSha, api_sha: sha },
    })
    await session.page.unroute(identity)
    expect(await inspect(session, assignment)).toMatchObject({ status: 'ADMITIDO' })
  } finally {
    await session.context.close()
  }
})

test('a Django outage preserves the served Nuxt revision', async ({ browser }) => {
  test.skip(recipe.profile !== 'staff', 'Uses the ordinary Panel staff context.')
  const options = reference('admission-django-outage', baseline.actors[0].key, '/es-co/panel/documents?by=project')
  const session = await openRoleSession(browser, options)
  try {
    const assignment = bindAdmission(options, {
      attempt: 'outage-first', browser: 'staff-context', instance: session.browserInstance,
    })
    expect(await inspect(session, assignment)).toMatchObject({ status: 'ADMITIDO' })
    const unavailable = (route) => route.fulfill({ status: 503, json: { code: 'unavailable' } })
    await session.page.route('**/api/**', unavailable)
    expect(await inspect(session, assignment)).toMatchObject({
      status: 'BLOQUEADO', reason: 'django_sin_respuesta_verificable',
      observed: { frontend_sha: sha, api_sha: 'N/D', frontend_instance: expect.any(String) },
    })
    await session.page.unroute('**/api/**', unavailable)
    await session.page.route('**/api/qa-admission-binding/**', unavailable)
    expect(await inspect(session, assignment)).toMatchObject({
      status: 'BLOQUEADO', reason: 'vinculo_privado_sin_respuesta_verificable',
      observed: { frontend_sha: sha, api_sha: sha },
    })
  } finally {
    await session.context.close()
  }
})

test('the same titular view refuses a foreign actor assignment', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 client and team.')
  const actual = reference('admission-foreign-actor', baseline.actors[0].key, '/es-co' + baseline.route)
  const other = reference('admission-expected-actor', baseline.actors[1].key, '/es-co' + baseline.route)
  const session = await openRoleSession(browser, actual)
  try {
    const proof = { attempt: 'actor-check', browser: 'b04-titular', instance: session.browserInstance }
    expect(await inspect(session, bindAdmission(other, proof))).toMatchObject({
      status: 'BLOQUEADO', reason: 'actor_o_ambito_distinto',
    })
    expect(await inspect(session, bindAdmission(actual, proof))).toMatchObject({ status: 'ADMITIDO' })
  } finally {
    await session.context.close()
  }
})

test('the original assignment refuses a second browser context', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 client.')
  const options = reference('admission-bound-browser', baseline.actors[1].key, '/es-co' + baseline.route)
  const first = await openRoleSession(browser, options)
  try {
    const second = await openRoleSession(browser, options)
    try {
      const proof = { attempt: 'browser-one', browser: 'titular', instance: first.browserInstance }
      const assignment = bindAdmission(options, proof)
      expect(await inspect(first, assignment)).toMatchObject({ status: 'ADMITIDO' })
      expect(await inspect(second, assignment)).toMatchObject({
        status: 'BLOQUEADO', reason: 'navegador_titular_distinto',
      })
      const pasted = { ...assignment, browser_instance: second.browserInstance }
      expect(await inspect(second, pasted)).toMatchObject({
        status: 'BLOQUEADO', reason: 'asignacion_privada_no_acreditada',
      })
      expect(() => bindAdmission(options, { ...proof, instance: second.browserInstance })).toThrow(/navegador titular/)
      const newProof = { ...proof, attempt: 'browser-two', instance: second.browserInstance }
      expect(await inspect(second, bindAdmission(options, newProof))).toMatchObject({ status: 'ADMITIDO' })
    } finally {
      await second.context.close()
    }
  } finally {
    await first.context.close()
  }
})

test('the correct actor is blocked if a required permission no longer agrees', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Uses the B04 Platform administrator.')
  const options = reference('admission-effective-permission', baseline.actors[0].key, '/es-co' + baseline.route)
  const session = await openRoleSession(browser, options)
  try {
    const assignment = bindAdmission(options, {
      attempt: 'permissions-first', browser: 'b04-titular', instance: session.browserInstance,
    })
    expect(assignment.permissions.evaluate_requests).toBe(true)
    const endpoint = '**/api/qa-admission-actor/**'
    await session.page.route(endpoint, async (route) => {
      const response = await route.fetch()
      const original = await response.json()
      await route.fulfill({ response, json: { ...original, permissions: { ...original.permissions, evaluate_requests: false } } })
    })
    expect(await inspect(session, assignment)).toMatchObject({
      status: 'BLOQUEADO', reason: 'permiso_del_guion_distinto',
      observed: { actor: { id: baseline.actors[0].id, role: 'admin' }, permissions: { evaluate_requests: false } },
    })
    await session.page.unroute(endpoint)
    expect(await inspect(session, assignment)).toMatchObject({ status: 'ADMITIDO' })
  } finally {
    await session.context.close()
  }
})

const anonymousCases = [
  ['login', '/es-co/platform/login'],
  ['register', '/es-co/platform/login'],
  ['recover', '/es-co/platform/forgot-password'],
]
for (const [mode, route] of anonymousCases) {
  test('admission preserves the ordinary anonymous ' + mode + ' entry', async ({ browser }) => {
    test.skip(recipe.profile !== 'b04', 'Uses the anonymous Platform routes.')
    const actor = mode === 'register' ? 'qa-pending@example.test' : baseline.actors[0].key
    const options = reference('admission-' + mode, actor, route, mode)
    const session = await openRoleSession(browser, options, { openLoginForm: true })
    try {
      const assignment = bindAdmission(options, {
        attempt: mode + '-first', browser: 'anonymous-b04', instance: session.browserInstance,
      })
      expect(await inspect(session, assignment)).toMatchObject({
        status: 'ADMITIDO', access_mode: mode, observed: { route, authenticated: false },
      })
      expect(await session.check()).toMatchObject({ route, authenticated: false, actor: null })
    } finally {
      await session.context.close()
    }
  })
}
