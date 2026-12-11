import assert from 'node:assert/strict'
import {
  constants, createHash, createHmac, generateKeyPairSync, privateDecrypt, randomUUID,
} from 'node:crypto'
import { access, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { setTimeout as wait } from 'node:timers/promises'
import { pinRoleSessionMailbox, serveRoleSessionMailbox } from './role-session-mailbox.js'

const recipient = '78e6bd01-7889-4dbd-bbe8-a51fedd49d8c'
const attempt = 'pa316-sandbox'
const fixture = {
  case: 'pa-316-01', copy: { id: 'a'.repeat(64), sha: 'b'.repeat(40) },
  origin: 'http://127.0.0.1:18090', scope: { project_id: 35 },
  actor: { id: 20, role: 'admin', key: 'qa-b04-admin@example.test' },
  mode: 'login', surface: 'platform',
}

function sign(secret, purpose, payload) {
  return createHmac('sha256', secret).update(purpose + '.' + payload, 'ascii').digest('hex')
}

async function registered(t) {
  const directory = await mkdtemp(join(tmpdir(), 'projectapp-qa-mailbox-'))
  t.after(() => rm(directory, { recursive: true, force: true }))
  const { publicKey, privateKey } = generateKeyPairSync('rsa', { modulusLength: 2048 })
  const { n, e } = publicKey.export({ format: 'jwk' })
  const fingerprint = createHash('sha256').update(n + '.' + e, 'ascii').digest('hex')
  await writeFile(join(directory, 'client.json'), JSON.stringify({ version: 1, recipient, attempt, n, e }))
  return { directory, recipient, attempt, fingerprint, privateKey }
}

async function readJson(path) {
  for (let count = 0; count < 60; count++) {
    try {
      return JSON.parse(await readFile(path, 'utf8'))
    } catch (error) {
      if (error.code !== 'ENOENT') throw error
    }
    await wait(100)
  }
  throw new Error('No llegó la respuesta del expediente.')
}

async function send(directory, secret, sequence, channel, id, action) {
  const payload = Buffer.from(JSON.stringify({ version: 1, sequence, channel, id, action })).toString('base64')
  await writeFile(join(directory, 'request-' + sequence + '.json'),
    JSON.stringify({ payload, mac: sign(secret, 'request', payload) }), { flag: 'wx' })
  const envelope = await readJson(join(directory, 'response-' + sequence + '.json'))
  assert.equal(envelope.mac, sign(secret, 'response', envelope.payload))
  return JSON.parse(Buffer.from(envelope.payload, 'base64').toString())
}

test('pins a client to the fingerprint confirmed for the assigned recipient', async (t) => {
  const registration = await registered(t)

  await assert.rejects(pinRoleSessionMailbox({ ...registration, fingerprint: 'd'.repeat(64) }),
    /no coincide con la huella/)
  await assert.rejects(pinRoleSessionMailbox({ ...registration, recipient: randomUUID() }),
    /titular y el intento/)
})

test('a qualified client can check the same context once per request and close it', async (t) => {
  const registration = await registered(t)
  const mailbox = await pinRoleSessionMailbox(registration)
  const states = []
  const session = {
    fixture: { ...fixture, expires_at: Math.floor(Date.now() / 1000) + 12 },
    context: { close: async () => states.push('closed') },
    check: async () => ({ authenticated: false, route: '/es-co/platform/login' }),
  }
  const admission = { status: 'ADMITIDO', case_id: fixture.case, observed: { authenticated: false } }
  const actions = new Map([
    ['check', () => states.push('checked')], ['login', () => states.push('login')],
    ['preflight', () => admission],
  ])
  const worker = serveRoleSessionMailbox(session, mailbox, actions, false, () => {})
  const ready = await readJson(join(mailbox.directory, 'offer.json'))
  const secret = privateDecrypt({
    key: registration.privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256',
  }, Buffer.from(ready.permission, 'base64'))
  assert.equal(ready.mac, sign(secret, 'offer', ready.payload))
  const offer = JSON.parse(Buffer.from(ready.payload, 'base64').toString())
  const id = randomUUID()

  const checked = await send(mailbox.directory, secret, 1, offer.channel, id, 'check')
  const repeated = await send(mailbox.directory, secret, 2, offer.channel, id, 'check')
  const reserved = await send(mailbox.directory, secret, 3, offer.channel, randomUUID(), 'login')
  const preflight = await send(mailbox.directory, secret, 4, offer.channel, randomUUID(), 'preflight')
  const closed = await send(mailbox.directory, secret, 5, offer.channel, randomUUID(), 'quit')
  await worker

  assert.equal(checked.result.route, '/es-co/platform/login')
  assert.equal(checked.copy.id, fixture.copy.id)
  assert.equal(repeated.event, 'rejected')
  assert.match(repeated.reason, /repetida/)
  assert.equal(reserved.event, 'rejected')
  assert.deepEqual(preflight.result, admission)
  assert.equal(closed.event, 'closed')
  assert.deepEqual(states, ['checked', 'closed'])
  await assert.rejects(access(join(mailbox.directory, 'offer.json')), { code: 'ENOENT' })
})

test('an expired reference never delivers a permission to the mailbox', async (t) => {
  const registration = await registered(t)
  const mailbox = await pinRoleSessionMailbox(registration)
  const session = {
    fixture: { ...fixture, expires_at: Math.floor(Date.now() / 1000) - 1 },
    context: { close: async () => {} },
    check: async () => ({ authenticated: false }),
  }

  await assert.rejects(serveRoleSessionMailbox(session, mailbox, new Map(), false, () => {}), /venció/)

  await assert.rejects(access(join(mailbox.directory, 'offer.json')), { code: 'ENOENT' })
})
