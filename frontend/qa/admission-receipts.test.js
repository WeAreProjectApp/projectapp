import assert from 'node:assert/strict'
import { test } from 'node:test'
import { normalizeReceipt, summarizeAttempt, validateDeliveryPreflight } from './admission-receipts.js'

const sha = 'a'.repeat(40)
const copy = 'b'.repeat(64)
const firstBoot = '1'.repeat(32)
const secondBoot = '2'.repeat(32)
const browser = '3'.repeat(32)
const identity = {
  frontend_sha: sha, api_sha: sha, boot_id: firstBoot, launch_id: '4'.repeat(32),
  frontend_instance: '5'.repeat(32), api_instance: '6'.repeat(32), browser_instance: browser,
  authenticated: true, actor: { id: 10, role: 'admin' }, scope: { project_id: 2 },
}

function receipt(phase, extra = {}) {
  return {
    schema_version: 1, case_id: 'pa-317-c08', attempt_id: 'attempt-1',
    copy_id: copy, expected_sha: sha, origin: 'http://127.0.0.1:4171',
    browser_ref: 'qa-tab-1', access_mode: 'prepare', expected_actor: { id: 10, role: 'admin' },
    expected_scope: { project_id: 2 }, phase, status: 'COMPROBADO', ...extra,
  }
}

test('keeps unknown milestones separate from sourced attempt timestamps', () => {
  const result = summarizeAttempt([
    receipt('assignment', { observed_at_utc: '2026-12-11T09:00:00Z' }),
    receipt('start', { observed_at_utc: '2026-12-11T08:55:00Z' }),
    receipt('dev_ready', { observed: identity }),
    receipt('preflight', { observed: identity, status: 'ADMITIDO' }),
    receipt('first_action', { observed: identity }),
    receipt('return'),
  ])
  assert.equal(result.status, 'DEVUELTO')
  assert.equal(result.last_safe.phase, 'first_action')
  assert.equal(result.timeline.start[0].observed_at_utc, '2026-12-11T08:55:00.000Z')
  assert.equal(result.timeline.verdict, 'N/D')
  assert.equal(result.timeline.dev_ready[0].observed_at_utc, 'N/D')
})

test('keeps the last safe point until the changed runtime has a fresh preflight', () => {
  const prior = receipt('preflight', { observed: identity, status: 'ADMITIDO', observed_at_utc: '2026-12-11T14:00:00Z' })
  const interruption = receipt('interruption', {
    status: 'BLOQUEADO', reason: 'transport_unavailable', observed_at_utc: '2026-12-11T14:02:00Z',
  })
  const recovered = receipt('recovery', {
    observed: { ...identity, boot_id: secondBoot }, observed_at_utc: '2026-12-11T14:03:00Z',
  })
  const pending = summarizeAttempt([prior, interruption, recovered])
  assert.equal(pending.status, 'BLOQUEADO')
  assert.ok(pending.revalidate.includes('wsl_boot'))
  assert.equal(pending.last_safe.observed.boot_id, firstBoot)

  const recheck = receipt('preflight', {
    status: 'ADMITIDO', observed: { ...identity, boot_id: secondBoot }, observed_at_utc: '2026-12-11T14:04:00Z',
  })
  const resumed = summarizeAttempt([prior, interruption, recovered, recheck])
  assert.equal(resumed.status, 'ADMITIDO')
  assert.equal(resumed.last_safe.observed.boot_id, secondBoot)
})

const lastGood = receipt('preflight', {
  event_id: 'a'.repeat(32), observed_at_utc: '2026-12-11T14:00:00Z', observed: identity, status: 'ADMITIDO',
})
const outage = receipt('interruption', {
  observed_at_utc: '2026-12-11T14:02:00Z', status: 'BLOQUEADO', reason: 'wsl_down',
})
const afterOutage = receipt('recovery', {
  observed_at_utc: '2026-12-11T14:03:00Z', observed: { ...identity, boot_id: secondBoot },
})

const oldPreflights = [
  ['replayed', lastGood],
  ['delayed', { ...lastGood, event_id: 'b'.repeat(32), observed_at_utc: '2026-12-11T14:00:30Z' }],
  ['contradictory', { ...lastGood, event_id: 'c'.repeat(32), observed_at_utc: '2026-12-11T14:04:00Z' }],
  ['undated', { ...lastGood, event_id: 'd'.repeat(32), observed_at_utc: 'N/D' }],
]
for (const [kind, old] of oldPreflights) {
  test('does not reopen admission from a ' + kind + ' preflight', () => {
    const closed = summarizeAttempt([lastGood, outage, afterOutage, old])
    assert.equal(closed.status, 'BLOQUEADO')
    assert.ok(closed.revalidate.includes('wsl_down'))
    assert.ok(closed.revalidate.includes('wsl_boot'))
    assert.equal(closed.last_safe.observed.boot_id, firstBoot)
  })
}

test('reopens admission with a newer preflight from the accredited recovery', () => {
  const fresh = receipt('preflight', {
    observed_at_utc: '2026-12-11T14:05:00Z', observed: { ...identity, boot_id: secondBoot }, status: 'ADMITIDO',
  })
  const opened = summarizeAttempt([lastGood, outage, afterOutage, oldPreflights[1][1], fresh])
  assert.equal(opened.status, 'ADMITIDO')
  assert.equal(opened.last_safe.observed.boot_id, secondBoot)
  assert.equal(opened.last_safe.observed_at_utc, '2026-12-11T14:05:00.000Z')
})

test('keeps an undated recovery pending until its time can be sourced', () => {
  const withoutTime = { ...afterOutage, observed_at_utc: 'N/D' }
  const fresh = receipt('preflight', {
    observed_at_utc: '2026-12-11T14:05:00Z', observed: { ...identity, boot_id: secondBoot }, status: 'ADMITIDO',
  })
  const pending = summarizeAttempt([lastGood, outage, withoutTime, fresh])
  assert.equal(pending.status, 'BLOQUEADO')
  assert.equal(pending.timeline.recovery[0].observed_at_utc, 'N/D')
  assert.equal(summarizeAttempt([lastGood, outage, withoutTime, afterOutage, fresh]).status, 'ADMITIDO')
})

test('blocks a preflight with incomplete runtime or capability evidence', () => {
  const scenarios = [
    { observed: { ...identity, frontend_sha: 'd'.repeat(40) } },
    { observed: { ...identity, browser_instance: undefined } },
    { observed: identity, required_capabilities: ['download'], capabilities: { download: 'PENDIENTE' } },
  ]
  for (const scenario of scenarios) {
    const pending = summarizeAttempt([receipt('preflight', { ...scenario, status: 'ADMITIDO' })])
    assert.equal(pending.status, 'BLOQUEADO')
    assert.equal(pending.last_safe, 'N/D')
  }
})

test('sanitizes receipts before correlating one attempt', () => {
  const dirty = normalizeReceipt(receipt('preflight', {
    token: 'secret-content', reason: 'Bearer secret-content',
    observed: { ...identity, cookie: 'secret-content', route: '/panel/login?token=secret-content' },
  }))
  assert.equal(JSON.stringify(dirty).includes('secret-content'), false)
  assert.throws(() => summarizeAttempt([receipt('start'), receipt('dev_ready', { attempt_id: 'attempt-2' })]), /único caso e intento/)
})

const binding = {
  case_id: 'pa-317-c08', attempt_id: 'attempt-1', origin: 'http://127.0.0.1:4171',
  copy_id: copy, expected_sha: sha, browser_ref: 'qa-tab-1', browser_instance: browser,
  route: '/es-co/panel/documents', access_mode: 'prepare', actor: { id: 10, role: 'admin' },
  scope: { project_id: 2 }, permissions: { panel_login: true }, capabilities: ['download'],
  expires_at: 1767226500,
}
const live = {
  nuxt: { instance_id: identity.frontend_instance },
  django: { instance_id: identity.api_instance, boot_id: firstBoot, launch_id: identity.launch_id, runtime: 'linux' },
}
const titular = receipt('preflight', {
  status: 'ADMITIDO', source: 'navegador', observed_at_utc: '2026-01-01T00:00:01Z',
  expected_permissions: binding.permissions, required_capabilities: ['download'],
  capabilities: { download: 'COMPROBADO' },
  observed: { ...identity, runtime: 'linux', route: binding.route, permissions: binding.permissions },
})
const intake = { receipt: titular, binding, runtime: live, not_before: '2026-01-01T00:00:00Z' }

test('accepts the bound titular proof for delivery', () => {
  assert.equal(validateDeliveryPreflight(intake).valid, true)
})

test('rejects a receipt issued before the bound context', () => {
  assert.equal(validateDeliveryPreflight({ ...intake, not_before: '2026-01-01T00:00:02Z' }).valid, false)
})

test('rejects a proof from another browser instance', () => {
  const changed = { ...titular, observed: { ...titular.observed, browser_instance: '7'.repeat(32) } }
  assert.equal(validateDeliveryPreflight({ ...intake, receipt: changed }).valid, false)
})

test('rejects a proof from the previous runtime', () => {
  const restarted = { ...live, django: { ...live.django, boot_id: secondBoot } }
  assert.equal(validateDeliveryPreflight({ ...intake, runtime: restarted }).valid, false)
})

test('rejects a proof that drops a required capability', () => {
  const changed = { ...titular, required_capabilities: [], capabilities: {} }
  assert.equal(validateDeliveryPreflight({ ...intake, receipt: changed }).valid, false)
})
