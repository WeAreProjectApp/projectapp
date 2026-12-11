import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'
import { buildAssignment } from './admission-browser.js'
import { openRoleSession, roleFixture } from './role-login-session.js'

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

test('the titular browser verifies the synthetic download by selecting its bytes', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 Platform project.')
  const options = reference('admission-files', baseline.actors[1].key, '/es-co' + baseline.route)
  const session = await openRoleSession(browser, options)
  try {
    const assignment = buildAssignment(session.fixture, {
      attempt: 'files-first', browser: 'b04-titular', capabilities: ['file_select', 'download'],
    })
    const probe = await session.context.newPage()
    await probe.goto(origin + '/__qa/admission')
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
    expect(JSON.parse(await output.textContent())).toMatchObject({
      status: 'ADMITIDO', attempt_id: 'files-first', observed: {
        frontend_sha: sha, api_sha: sha, actor: { id: baseline.actors[1].id, role: 'client' },
        scope: { project_id: baseline.project.id },
      },
      capabilities: { file_select: 'COMPROBADO', download: 'COMPROBADO' },
    })

    // Keep a file selection from the first attempt in flight while assigning the next.
    await probe.evaluate(() => {
      const original = File.prototype.text
      window.qaOriginalFileText = original
      File.prototype.text = function () {
        const bytes = original.call(this)
        return new Promise((resolve) => { window.qaCompleteOldSelection = async () => resolve(await bytes) })
      }
    })
    await probe.getByLabel('Seleccionar archivo de prueba').setInputFiles(downloadPath)
    await expect.poll(() => probe.evaluate(() => typeof window.qaCompleteOldSelection)).toBe('function')

    const next = { ...assignment, attempt_id: 'files-second' }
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
    const assignment = buildAssignment(session.fixture, { attempt: 'staff-1', browser: 'staff-context' })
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

test('the same titular view refuses a foreign actor assignment', async ({ browser }) => {
  test.skip(recipe.profile !== 'b04', 'Requires the B04 client and team.')
  const options = reference('admission-foreign-actor', baseline.actors[1].key, '/es-co' + baseline.route)
  const session = await openRoleSession(browser, options)
  try {
    const assignment = buildAssignment(session.fixture, { attempt: 'wrong-actor-first', browser: 'b04-titular' })
    const other = { ...assignment, actor: { ...assignment.actor, id: baseline.actors[0].id } }
    expect(await inspect(session, other)).toMatchObject({ status: 'BLOQUEADO', reason: 'actor_o_ambito_distinto' })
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
      const assignment = buildAssignment(session.fixture, { attempt: mode + '-first', browser: 'anonymous-b04' })
      expect(await inspect(session, assignment)).toMatchObject({
        status: 'ADMITIDO', access_mode: mode, observed: { route, authenticated: false },
      })
      expect(await session.check()).toMatchObject({ route, authenticated: false, actor: null })
    } finally {
      await session.context.close()
    }
  })
}
