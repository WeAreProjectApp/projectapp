import { randomUUID } from 'node:crypto'
import { constants, closeSync, fstatSync, linkSync, lstatSync, mkdirSync, openSync, readFileSync, readdirSync, unlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

export const phases = [
  'assignment', 'start', 'dev_ready', 'preflight', 'first_action', 'wait', 'retry',
  'interruption', 'recovery', 'verdict', 'return', 'record',
]

const statuses = new Set(['ADMITIDO', 'BLOQUEADO', 'COMPROBADO', 'PENDIENTE', 'N/D'])
const ref = /^[a-z0-9][a-z0-9._:-]{0,95}$/i
const sha = /^[a-f0-9]{40}$/
const token = /^[a-f0-9-]{32,36}$/
const trustedLocalOrigin = /^http:\/\/(?:127\.0\.0\.1|localhost|\[::1\]):[1-9][0-9]{0,4}$/
const permissions = ['project_id', 'workspace_id', 'client_user_id', 'client_profile_id']

function pick(source, fields) {
  return Object.fromEntries(Object.entries(fields).flatMap(([key, rule]) => {
    const value = source?.[key]
    return typeof value === 'string' && rule.test(value) ? [[key, value]] : []
  }))
}

function scope(value) {
  return Object.fromEntries(permissions.filter((key) => value?.[key] === null
    || Number.isSafeInteger(value?.[key]) && value[key] > 0).map((key) => [key, value[key]]))
}

function permissionsFor(value) {
  return Object.fromEntries(['panel_login', 'company_accounting', 'evaluate_requests']
    .filter((key) => typeof value?.[key] === 'boolean').map((key) => [key, value[key]]))
}

function actor(value) {
  return Number.isSafeInteger(value?.id) && value.id > 0 && ref.test(value.role ?? '')
    ? { id: value.id, role: value.role }
    : undefined
}

function time(value) {
  return typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/.test(value)
    && Number.isFinite(Date.parse(value)) ? new Date(value).toISOString() : 'N/D'
}

export function normalizeReceipt(event) {
  if (event?.schema_version !== 1 || !ref.test(event.case_id ?? '') || !ref.test(event.attempt_id ?? '')
      || !/^[a-f0-9]{64}$/.test(event.copy_id) || !trustedLocalOrigin.test(event.origin)
      || !sha.test(event.expected_sha) || !phases.includes(event.phase) || !statuses.has(event.status)) {
    throw new Error('Recibo inválido para el caso, intento y copia de QA DEV.')
  }
  const observed = event.observed ?? {}
  return {
    schema_version: 1,
    case_id: event.case_id,
    attempt_id: event.attempt_id,
    copy_id: event.copy_id,
    origin: event.origin,
    expected_sha: event.expected_sha,
    phase: event.phase,
    status: event.status,
    observed_at_utc: time(event.observed_at_utc),
    ...pick(event, {
      event_id: token, previous_attempt_id: ref, browser_ref: ref, source: ref, owner: ref, reason: ref, evidence_ref: ref,
      access_mode: /^(prepare|login|register|recover)$/,
    }),
    ...(actor(event.expected_actor) ? { expected_actor: actor(event.expected_actor) } : {}),
    ...(event.expected_scope ? { expected_scope: scope(event.expected_scope) } : {}),
    ...(event.expected_permissions ? { expected_permissions: permissionsFor(event.expected_permissions) } : {}),
    ...(Array.isArray(event.required_capabilities) ? {
      required_capabilities: ['file_select', 'download'].filter((key) => event.required_capabilities.includes(key)),
    } : {}),
    capabilities: pick(event.capabilities, { file_select: /^(COMPROBADO|PENDIENTE)$/, download: /^(COMPROBADO|PENDIENTE)$/ }),
    observed: {
      ...pick(observed, {
        frontend_sha: /^(N\/D|[a-f0-9]{40})$/,
        api_sha: /^(N\/D|[a-f0-9]{40})$/,
        boot_id: token, runtime: ref, launch_id: token, frontend_instance: token, api_instance: token,
        browser_instance: token, route: /^\/[a-zA-Z0-9/_~.-]{0,200}$/,
      }),
      ...(typeof observed.authenticated === 'boolean' ? { authenticated: observed.authenticated } : {}),
      ...(actor(observed.actor) ? { actor: actor(observed.actor) } : {}),
      ...(observed.scope ? { scope: scope(observed.scope) } : {}),
      ...(observed.permissions ? { permissions: permissionsFor(observed.permissions) } : {}),
    },
  }
}

function fingerprint(event) {
  const { observed } = event
  return {
    copy: event.copy_id, origin: event.origin, revision: event.expected_sha, actor: event.expected_actor,
    scope: event.expected_scope, permissions: event.expected_permissions,
    mode: event.access_mode, browser: event.browser_ref,
    nuxt: observed.frontend_sha, django: observed.api_sha, wsl_boot: observed.boot_id,
    launch: observed.launch_id, frontend_instance: observed.frontend_instance,
    api_instance: observed.api_instance, browser_instance: observed.browser_instance,
  }
}

function validPreflight(event) {
  const { observed } = event
  return event.phase === 'preflight' && event.status === 'ADMITIDO'
    && observed.frontend_sha === event.expected_sha && observed.api_sha === event.expected_sha
    && Boolean(observed.boot_id && observed.launch_id && observed.frontend_instance && observed.api_instance
      && observed.browser_instance && event.browser_ref && event.expected_actor && event.access_mode)
    && (event.access_mode === 'prepare'
      ? observed.authenticated === true && observed.actor?.id === event.expected_actor.id
        && observed.actor.role === event.expected_actor.role
        && Object.entries(event.expected_scope ?? {}).every(([key, value]) => observed.scope?.[key] === value)
        && Object.entries(event.expected_permissions ?? {}).every(([key, value]) => observed.permissions?.[key] === value)
      : observed.authenticated === false)
    && (event.required_capabilities ?? []).every((key) => event.capabilities[key] === 'COMPROBADO')
}

function equalFields(actual, expected) {
  const entries = Object.entries(expected ?? {})
  return Object.keys(actual ?? {}).length === entries.length
    && entries.every(([key, value]) => actual?.[key] === value)
}

export function validateDeliveryPreflight({ receipt, binding, runtime, not_before: notBefore }) {
  const event = normalizeReceipt(receipt)
  const { observed } = event
  const { nuxt, django } = runtime
  const at = Date.parse(event.observed_at_utc)
  const boundary = Date.parse(notBefore)
  const exactContext = event.case_id === binding.case_id && event.attempt_id === binding.attempt_id
    && event.copy_id === binding.copy_id && event.origin === binding.origin
    && event.expected_sha === binding.expected_sha && event.browser_ref === binding.browser_ref
    && event.access_mode === binding.access_mode && event.source === 'navegador'
    && event.expected_actor?.id === binding.actor.id && event.expected_actor.role === binding.actor.role
    && equalFields(event.expected_scope, binding.scope) && equalFields(event.expected_permissions, binding.permissions)
    && observed.route === new URL(binding.route, binding.origin).pathname
  const exactRuntime = observed.frontend_instance === nuxt.instance_id && observed.api_instance === django.instance_id
    && observed.launch_id === django.launch_id && observed.boot_id === django.boot_id
    && observed.runtime === django.runtime && observed.browser_instance === binding.browser_instance
  const capabilities = event.required_capabilities ?? []
  const sameCapabilities = binding.capabilities.length === capabilities.length
    && binding.capabilities.every((key) => capabilities.includes(key))
  const fresh = Number.isFinite(boundary) && at >= boundary && at < binding.expires_at * 1000 && at <= Date.now()
  return { valid: Boolean(validPreflight(event) && exactContext && exactRuntime && sameCapabilities && fresh), receipt: event }
}

const runtimeFields = ['copy', 'origin', 'revision', 'nuxt', 'django', 'wsl_boot', 'launch', 'frontend_instance', 'api_instance']

function differentContext(expected, current, keys = Object.keys(current)) {
  if (!expected) return []
  return keys.filter((key) => current[key] !== undefined && current[key] !== 'N/D'
    && expected[key] !== undefined && expected[key] !== 'N/D'
    && JSON.stringify(current[key]) !== JSON.stringify(expected[key]))
}

export function summarizeAttempt(rawEvents) {
  const events = rawEvents.map(normalizeReceipt)
  if (!events.length) throw new Error('El intento todavía no tiene recibos.')
  const { case_id, attempt_id } = events[0]
  if (events.some((event) => event.case_id !== case_id || event.attempt_id !== attempt_id)) {
    throw new Error('La correlación exige un único caso e intento.')
  }
  const timeline = Object.fromEntries(phases.map((phase) => [phase, []]))
  const seen = new Set()
  let pending = ['preflight']
  let lastSafe = null
  let anchor = null
  let admittedAt = -Infinity
  let recheckAfter = -Infinity
  let unknownBoundary = false
  let recovered = null
  let returned = false
  for (const event of events) {
    timeline[event.phase].push(event)
    if (returned || (event.event_id && seen.has(event.event_id))) continue
    if (event.event_id) seen.add(event.event_id)

    const at = event.observed_at_utc === 'N/D' ? null : Date.parse(event.observed_at_utc)
    const current = fingerprint(event)
    if (validPreflight(event)) {
      const freshnessRequired = recheckAfter !== -Infinity || admittedAt !== -Infinity
      if (unknownBoundary || (at === null ? freshnessRequired : at <= Math.max(admittedAt, recheckAfter))) continue
      if (differentContext(recovered?.identity, current, runtimeFields).length) {
        pending = [...new Set([...pending, 'recuperacion_distinta'])]
        continue
      }
      admittedAt = at ?? admittedAt
      anchor = current
      pending = []
      lastSafe = event
      continue
    }

    if (at !== null && at < admittedAt) continue
    const drift = differentContext(anchor, current)
    const recovery = event.phase === 'recovery' && event.status === 'COMPROBADO'
    returned = event.phase === 'return'
    const interruption = event.status === 'BLOQUEADO' || event.phase === 'interruption' || returned
    if (drift.length || interruption || recovery) {
      const followsBoundary = at !== null && at >= recheckAfter
      pending = [...new Set([...pending, ...drift, ...(interruption || recovery ? [event.reason ?? event.phase] : [])])]
      if (recovery && (at ?? -Infinity) >= (recovered?.at ?? -Infinity)) {
        recovered = { identity: current, at }
      }
      if (recovery && followsBoundary) unknownBoundary = false
      if (at === null) unknownBoundary = true
      else recheckAfter = Math.max(recheckAfter, at)
    }
    if ((event.phase === 'dev_ready' && !anchor || !pending.length) && event.status === 'COMPROBADO') {
      lastSafe = event
    }
  }
  return {
    case_id, attempt_id,
    status: returned ? 'DEVUELTO' : pending.length ? 'BLOQUEADO' : 'ADMITIDO',
    revalidate: pending,
    last_safe: lastSafe ?? 'N/D',
    timeline: Object.fromEntries(Object.entries(timeline).map(([phase, records]) => [phase, records.length ? records : 'N/D'])),
  }
}

function privateDirectory(path) {
  const entry = lstatSync(path)
  if (!entry.isDirectory() || entry.uid !== process.getuid() || (entry.mode & 0o777) !== 0o700) {
    throw new Error('Los recibos necesitan un directorio QA privado y propio.')
  }
}

function directory(create) {
  if (process.env.DJANGO_ENV === 'production') throw new Error('El expediente de admisión pertenece a QA DEV.')
  const root = process.env.FAKE_DATA_ROOT
  if (!root || root !== resolve(root)) throw new Error('Indica la raíz absoluta de la copia QA.')
  privateDirectory(root)
  const privateRoot = join(root, 'private')
  privateDirectory(privateRoot)
  const ledger = join(privateRoot, 'admission-receipts')
  if (create) {
    try { mkdirSync(ledger, { mode: 0o700 }) } catch (error) {
      if (error.code !== 'EEXIST') throw error
    }
  }
  privateDirectory(ledger)
  return ledger
}

function save(path, entry) {
  const id = entry.event_id ?? randomUUID()
  const name = entry.case_id + '__' + entry.attempt_id + '__' + id + '.json'
  const destination = join(path, name)
  const temporary = join(path, '.' + randomUUID() + '.tmp')
  try {
    writeFileSync(temporary, JSON.stringify({...entry, event_id: id}) + '\n', { flag: 'wx', mode: 0o600 })
    try { linkSync(temporary, destination) } catch (error) {
      if (error.code !== 'EEXIST' || JSON.stringify(readReceipt(destination)) !== JSON.stringify({...entry, event_id: id})) throw error
    }
  } finally {
    try { unlinkSync(temporary) } catch { /* absent after a failed create */ }
  }
  return id
}

function readReceipt(path) {
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  try {
    const entry = fstatSync(fd)
    if (!entry.isFile() || entry.uid !== process.getuid() || (entry.mode & 0o777) !== 0o600 || entry.size > 16_384) {
      throw new Error('El recibo guardado no conserva sus permisos o formato.')
    }
    return JSON.parse(readFileSync(fd, 'utf8'))
  } finally {
    closeSync(fd)
  }
}

function main(action, caseId, attemptId) {
  if (action === 'validate-delivery') return validateDeliveryPreflight(JSON.parse(readFileSync(0, 'utf8')))
  const path = directory(action === 'append')
  if (action === 'append') {
    const entry = normalizeReceipt(JSON.parse(readFileSync(0, 'utf8')))
    return { case_id: entry.case_id, attempt_id: entry.attempt_id, event_id: save(path, entry) }
  }
  if (action !== 'show' || !ref.test(caseId ?? '') || !ref.test(attemptId ?? '')) {
    throw new Error('Usa append con JSON por stdin o show con caso e intento.')
  }
  const prefix = caseId + '__' + attemptId + '__'
  const entries = readdirSync(path).filter((name) => name.startsWith(prefix) && name.endsWith('.json'))
    .map((name) => {
      const file = join(path, name)
      return { entry: readReceipt(file), savedAt: lstatSync(file, { bigint: true }).mtimeNs, name }
    })
    .sort((left, right) => left.savedAt === right.savedAt ? left.name.localeCompare(right.name)
      : left.savedAt < right.savedAt ? -1 : 1)
    .map(({ entry }) => entry)
  return summarizeAttempt(entries)
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    console.log(JSON.stringify(main(...process.argv.slice(2)), null, 2))
  } catch {
    console.error('No se pudo registrar o conciliar el recibo privado de QA DEV.')
    process.exitCode = 1
  }
}
