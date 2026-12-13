import {
  constants as cryptoConstants, createHash, createHmac, createPublicKey, publicEncrypt,
  randomBytes, randomUUID, timingSafeEqual,
} from 'node:crypto'
import { constants as fsConstants } from 'node:fs'
import { lstat, open, realpath, rename, unlink, writeFile } from 'node:fs/promises'
import { isAbsolute, join } from 'node:path'
import { setTimeout as wait } from 'node:timers/promises'
import { RoleSessionError } from './role-login-session.js'

const version = 1
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/
const opaqueAttempt = /^[a-z0-9][a-z0-9-]{0,63}$/
const fingerprintFormat = /^[a-f0-9]{64}$/
const maxFileSize = 8 * 1024

function sameHex(left, right) {
  if (typeof left !== 'string' || !fingerprintFormat.test(left)) return false
  return timingSafeEqual(Buffer.from(left, 'hex'), Buffer.from(right, 'hex'))
}

async function readMessage(path) {
  let handle
  try {
    handle = await open(path, fsConstants.O_RDONLY | fsConstants.O_NOFOLLOW | fsConstants.O_NONBLOCK)
    const file = await handle.stat()
    if (!file.isFile() || file.nlink !== 1 || file.size > maxFileSize) return null
    const contents = Buffer.alloc(maxFileSize + 1)
    const { bytesRead } = await handle.read(contents, 0, contents.length, 0)
    if (bytesRead > maxFileSize) return null
    return JSON.parse(contents.subarray(0, bytesRead).toString('utf8'))
  } catch (error) {
    if (error.code === 'ENOENT') return undefined
    if (error.code === 'ELOOP' || error instanceof SyntaxError) return null
    throw error
  } finally {
    await handle?.close()
  }
}

async function writeMessage(directory, name, contents) {
  const temporary = join(directory, '.' + randomUUID() + '.tmp')
  try {
    await writeFile(temporary, JSON.stringify(contents) + '\n', { flag: 'wx', mode: 0o600 })
    await rename(temporary, join(directory, name))
  } finally {
    await unlink(temporary).catch((error) => {
      if (error.code !== 'ENOENT') throw error
    })
  }
}

function mac(secret, purpose, payload) {
  return createHmac('sha256', secret).update(purpose + '.' + payload, 'ascii').digest('hex')
}

function envelope(secret, purpose, data) {
  const payload = Buffer.from(JSON.stringify(data)).toString('base64')
  return { payload, mac: mac(secret, purpose, payload) }
}

function readRequest(secret, message) {
  if (typeof message?.payload !== 'string' || !sameHex(message.mac, mac(secret, 'request', message.payload))) {
    return null
  }
  try {
    const request = JSON.parse(Buffer.from(message.payload, 'base64').toString('utf8'))
    if (!request || Object.keys(request).sort().join(',') !== 'action,channel,id,sequence,version'
        || typeof request.id !== 'string' || !uuid.test(request.id)
        || !Number.isSafeInteger(request.sequence) || request.sequence < 1
        || typeof request.action !== 'string' || !/^[a-z]{1,12}$/.test(request.action)) return null
    return request
  } catch {
    return null
  }
}

export async function pinRoleSessionMailbox(options) {
  const { directory, recipient, attempt, fingerprint } = options
  if (!isAbsolute(directory) || !uuid.test(recipient) || !opaqueAttempt.test(attempt)
      || !fingerprintFormat.test(fingerprint)) {
    throw new RoleSessionError('Indica el expediente, su titular, el intento y la huella confirmada del cliente.')
  }
  const folder = await lstat(directory)
  if (!folder.isDirectory() || folder.uid !== process.getuid() || await realpath(directory) !== directory) {
    throw new RoleSessionError('El expediente de intercambio debe ser un directorio propio y directo.')
  }
  if (!directory.startsWith('/mnt/c/') && (folder.mode & 0o077) !== 0) {
    throw new RoleSessionError('El expediente de intercambio debe ser privado.')
  }
  const registration = await readMessage(join(directory, 'client.json'))
  if (registration?.version !== version || registration.recipient !== recipient || registration.attempt !== attempt
      || !/^[A-Za-z0-9_-]{342,683}$/.test(registration.n) || registration.e !== 'AQAB') {
    throw new RoleSessionError('Falta el registro del cliente para el titular y el intento indicados.')
  }
  const observed = createHash('sha256').update(registration.n + '.' + registration.e, 'ascii').digest('hex')
  if (!sameHex(fingerprint, observed)) {
    throw new RoleSessionError('La clave del cliente no coincide con la huella confirmada para la titular.')
  }
  const key = createPublicKey({ key: { kty: 'RSA', n: registration.n, e: registration.e }, format: 'jwk' })
  const lock = await open(join(directory, 'active.lock'), 'wx', 0o600)
  await lock.close()
  return { directory, recipient, attempt, key }
}

export async function serveRoleSessionMailbox(session, mailbox, actions, allowCaseActions, report) {
  const { directory, recipient, attempt, key } = mailbox
  const { fixture } = session
  const channel = randomUUID()
  const secret = randomBytes(32)
  const deadline = fixture.expires_at * 1_000
  const base = {
    version, channel, recipient, attempt, case: fixture.case, copy: fixture.copy,
    origin: fixture.origin, scope: fixture.scope, expected_actor: fixture.actor,
  }
  const allowed = new Set(['check', 'quit'])
  if (actions.has('preflight')) allowed.add('preflight')
  if (allowCaseActions) {
    if (fixture.mode === 'login') allowed.add('login')
    if (fixture.surface === 'platform' && fixture.scope.project_id) allowed.add('requests')
    if (fixture.surface === 'panel') allowed.add('history')
  }

  let offered = false
  const expiry = setTimeout(() => { void session.context.close().catch(() => {}) }, Math.max(0, deadline - Date.now()))
  try {
    const permission = publicEncrypt({
      key, padding: cryptoConstants.RSA_PKCS1_OAEP_PADDING, oaepHash: 'sha256',
    }, secret).toString('base64')
    const ready = await session.check()
    if (Date.now() >= deadline) throw new RoleSessionError('La referencia de ingreso venció.')
    const offer = envelope(secret, 'offer', {
      ...base, expires_at: fixture.expires_at, actions: [...allowed], ready,
    })
    await writeMessage(directory, 'offer.json', { ...offer, permission })
    offered = true
    report('offered', { ...base, expires_at: fixture.expires_at })

    const used = new Set()
    for (let sequence = 1; Date.now() < deadline; ) {
      const path = join(directory, 'request-' + sequence + '.json')
      const message = await readMessage(path)
      if (message === undefined) {
        await wait(250)
        continue
      }
      await unlink(path)
      const request = readRequest(secret, message)
      if (!request || request.version !== version || request.channel !== channel || !uuid.test(request.id)) {
        continue
      }
      const response = { ...base, sequence, id: request.id, action: request.action }
      if (request.sequence !== sequence || used.has(request.id)) {
        response.event = 'rejected'
        response.reason = 'Solicitud repetida o fuera de orden.'
      } else if (!allowed.has(request.action)) {
        response.event = 'rejected'
        response.reason = 'La acción no está habilitada para este intento.'
      } else if (Date.now() >= deadline) {
        response.event = 'rejected'
        response.reason = 'El permiso de QA venció.'
      } else if (request.action === 'quit') {
        await session.context.close()
        response.event = 'closed'
      } else {
        try {
          const result = await actions.get(request.action)(session)
          response.event = 'observed'
          response.result = request.action === 'preflight' ? result : { ...result, ...await session.check() }
        } catch (error) {
          response.event = 'rejected'
          response.reason = error instanceof RoleSessionError ? error.message : 'La acción no se completó en esta copia.'
        }
      }
      used.add(request.id)
      await writeMessage(directory, 'response-' + sequence + '.json', envelope(secret, 'response', response))
      if (response.event === 'closed') break
      sequence += 1
    }
  } finally {
    clearTimeout(expiry)
    try {
      if (offered) await unlink(join(directory, 'offer.json'))
    } finally {
      secret.fill(0)
    }
  }
}
