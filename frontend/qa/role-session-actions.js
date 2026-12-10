import { waitForNuxtApp } from '../e2e/helpers/navigation.js'
import { RoleSessionError } from './role-login-session.js'

export async function openRequests(session) {
  const { fixture, page } = session
  const projectId = fixture.scope.project_id
  if (fixture.surface !== 'platform' || !projectId || !(await session.check()).authenticated) {
    throw new RoleSessionError('Solicitudes requiere una sesión de Plataforma con el proyecto de la referencia.')
  }

  const route = '/es-co/platform/projects/' + projectId + '/changes'
  await page.goto(new URL(route, fixture.origin).href, { waitUntil: 'domcontentloaded' })
  await waitForNuxtApp(page)
  await page.getByRole('heading', { name: 'Solicitudes de cambio', exact: true }).waitFor()
  return { section: 'Solicitudes de cambio' }
}

export async function openDocumentHistory(session) {
  const { fixture, page } = session
  const assigned = new URL(fixture.route, fixture.origin).pathname.replace(/\/$/, '')
  const current = await session.check()
  if (fixture.surface !== 'panel' || !current.authenticated
      || !/^\/(?:es-co\/|en-us\/)?panel\/documents\/\d+\/edit$/.test(assigned)
      || current.route.replace(/\/$/, '') !== assigned) {
    throw new RoleSessionError('Historial requiere una sesión de Panel en el documento de la referencia.')
  }

  const tabs = page.getByTestId('entity-history-tabs')
  const selector = tabs.getByLabel('Secciones')
  if (await selector.isVisible()) await selector.selectOption('history')
  else await tabs.getByRole('tab', { name: 'Historial', exact: true }).click()
  await page.getByTestId('history-order').waitFor()
  return { section: 'Historial' }
}
