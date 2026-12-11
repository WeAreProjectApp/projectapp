import { createInterface } from 'node:readline'
import { parseArgs } from 'node:util'
import { chromium } from '@playwright/test'
import { verifyAssignment } from './admission-browser.js'
import { bindAdmission, openRoleSession, RoleSessionError } from './role-login-session.js'
import { openDocumentHistory, openRequests } from './role-session-actions.js'
import { pinRoleSessionMailbox, serveRoleSessionMailbox } from './role-session-mailbox.js'

const required = ['expected-sha', 'case', 'actor', 'origin', 'route']
const stringOptions = [...required, 'mode', 'project-id', 'workspace-id']
const options = Object.fromEntries(stringOptions.map((name) => [name, { type: 'string' }]))
options.headed = { type: 'boolean' }
for (const name of ['exchange-dir', 'recipient', 'attempt', 'client-fingerprint', 'browser-ref']) {
  options[name] = { type: 'string' }
}
options['allow-case-actions'] = { type: 'boolean' }
options.require = { type: 'string', multiple: true, default: [] }
const actions = new Map([
  ['check', () => ({})],
  ['login', (session) => session.submitLogin()],
  ['requests', openRequests],
  ['history', openDocumentHistory],
])

function report(event, data) {
  console.log(JSON.stringify({ event, ...data }))
}

function describe(error) {
  return error instanceof RoleSessionError ? error.message : 'La operación no se completó en la copia QA DEV.'
}

async function main() {
  let values
  try {
    values = parseArgs({ options }).values
  } catch {
    throw new RoleSessionError('Usa las opciones documentadas de la referencia de QA DEV.')
  }
  const {
    headed, recipient, attempt, 'client-fingerprint': fingerprint, 'exchange-dir': directory,
    'allow-case-actions': allowCaseActions, 'browser-ref': browserRef, require: capabilities, ...reference
  } = values
  reference.mode ??= 'prepare'
  if (required.some((name) => !reference[name]) || !['prepare', 'login', 'register', 'recover'].includes(reference.mode)) {
    throw new RoleSessionError('Indica SHA, caso, actor, origen, ruta y un modo de acceso.')
  }
  if (capabilities.length && !browserRef) {
    throw new RoleSessionError('Vincula las capacidades al navegador titular del preflight.')
  }
  if ((process.env.PWDEBUG && process.env.PWDEBUG !== '0')
      || /(^|[,\s])\*|pw:/.test(process.env.DEBUG || '')) {
    throw new RoleSessionError('Desactiva los diagnósticos de Playwright para abrir la sesión de QA.')
  }

  const mailbox = directory ? await pinRoleSessionMailbox({ directory, recipient, attempt, fingerprint }) : null
  const browser = await chromium.launch({ headless: !headed })
  let commands
  try {
    const session = await openRoleSession(browser, reference, { openLoginForm: true })
    const available = new Map(actions)
    if (browserRef) {
      const assignment = bindAdmission(reference, {
        attempt, browser: browserRef, instance: session.browserInstance, capabilities,
      })
      verifyAssignment(assignment)
      available.set('preflight', () => session.page.evaluate(async (input) => {
        const { inspectAdmission } = await import('/__qa/admission/client.js')
        return inspectAdmission(input, window)
      }, assignment))
    }
    if (mailbox) {
      await serveRoleSessionMailbox(session, mailbox, available, allowCaseActions, report)
      return
    }
    const { fixture } = session
    commands = createInterface({ input: process.stdin, crlfDelay: Infinity })
    report('ready', {
      case: fixture.case, mode: fixture.mode, origin: fixture.origin, copy: fixture.copy,
      expires_at: fixture.expires_at, expected_actor: fixture.actor, ...await session.check(),
    })
    for await (const input of commands) {
      const command = input.trim()
      if (command === 'quit') break
      try {
        const action = available.get(command)
        if (!action) throw new RoleSessionError('Acción de QA no disponible para este intento.')
        const evidence = await action(session)
        report(command, command === 'preflight' ? evidence : { ...evidence, ...await session.check() })
      } catch (error) {
        report('error', { message: describe(error) })
      }
    }
  } finally {
    commands?.close()
    await browser.close()
  }
}

main().catch((error) => {
  report('error', { message: describe(error) })
  process.exitCode = 1
})
