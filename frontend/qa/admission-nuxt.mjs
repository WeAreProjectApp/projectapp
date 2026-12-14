import { execFileSync } from 'node:child_process'
import { randomBytes, randomUUID } from 'node:crypto'
import { closeSync, constants, fstatSync, openSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { addDevServerHandler, addPluginTemplate, defineNuxtModule } from '@nuxt/kit'
import { createError, defineEventHandler, getRequestHeader, getRequestURL, setResponseHeader } from 'h3'

const prefix = '/__qa/admission'
const fullSha = /^[a-f0-9]{40}$/
const launchFile = /^qa-admission-([a-f0-9]{32})\.json$/
const copyId = /^[a-f0-9]{64}$/

function parseRuntime() {
  const path = process.env.QA_ADMISSION_RUNTIME_FILE
  const root = process.env.FAKE_DATA_ROOT
  const filename = launchFile.exec(path?.split('/').pop() ?? '')
  if (!root || !filename || dirname(path) !== join(root, 'private')) {
    throw new Error('El marcador de admisión debe pertenecer a la raíz privada de QA DEV.')
  }
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  try {
    const stat = fstatSync(fd)
    if (!stat.isFile() || stat.uid !== process.getuid() || (stat.mode & 0o777) !== 0o600 || stat.size > 4096) {
      throw new Error('El marcador de admisión de QA DEV no es privado o válido.')
    }
    const marker = JSON.parse(readFileSync(fd, 'utf8'))
    const { origin, api_origin, launch_id, sha, copy_id, boot_id, runtime } = marker
    const loopback = /^http:\/\/(?:127\.0\.0\.1|localhost|\[::1\]):[1-9][0-9]{0,4}$/
    if (marker.schema_version !== 1 || !loopback.test(origin) || !loopback.test(api_origin)
        || launch_id !== filename[1] || !fullSha.test(sha) || !copyId.test(copy_id)
        || !/^[a-f0-9-]{36}$/.test(boot_id) || !/^[a-z0-9_.-]{1,64}$/i.test(runtime)
        || process.env.DJANGO_DEV_TARGET !== api_origin
        || readFileSync('/proc/sys/kernel/random/boot_id', 'utf8').trim() !== boot_id) {
      throw new Error('El arranque de Nuxt no pertenece a la copia y proxy de QA DEV.')
    }
    return { schema_version: 1, origin, api_origin, launch_id, sha, copy_id, boot_id, runtime }
  } finally {
    closeSync(fd)
  }
}

function gitSource(directory) {
  return (...args) => execFileSync('git', args, {
    cwd: directory, encoding: 'utf8', timeout: 5_000, stdio: ['ignore', 'pipe', 'pipe'],
  }).trim()
}

function page(nonce) {
  return '<!doctype html><html lang="es"><meta charset="utf-8">'
    + '<meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<title>Preflight de QA DEV</title><main><h1>Preflight de QA DEV</h1>'
    + '<p>Instancia titular <output id="qa-browser-instance"></output></p>'
    + '<p>Huella de preparación <output id="qa-prepare-proof"></output></p>'
    + '<label for="qa-assignment">Asignación del intento</label><br>'
    + '<textarea id="qa-assignment" rows="5" cols="55"></textarea><br>'
    + '<a id="qa-download" download="projectapp-qa-preflight.txt">Descargar comprobante de prueba</a><br>'
    + '<label for="qa-file">Seleccionar archivo de prueba</label> <input type="file" id="qa-file" accept=".txt,text/plain"><br>'
    + '<output id="qa-file-state" role="status"></output><br>'
    + '<button id="qa-open-case" type="button">Abrir vista del caso</button> '
    + '<button id="qa-prepare-session" type="button" hidden>Preparar sesión</button> '
    + '<button id="qa-check" type="button">Comprobar admisión</button>'
    + '<pre id="qa-result" role="status"></pre></main>'
    + '<script nonce="' + nonce + '" type="module" src="' + prefix + '/client.js"></script></html>'
}

export default defineNuxtModule({
  setup(_options, nuxt) {
    if (!nuxt.options.dev || process.env.DJANGO_ENV === 'production' || !process.env.QA_ADMISSION_RUNTIME_FILE) return
    const marker = parseRuntime()
    const source = resolve(nuxt.options.rootDir, '..')
    const git = gitSource(source)
    const sha = git('rev-parse', 'HEAD')
    if (git('rev-parse', '--show-toplevel') !== source || !fullSha.test(sha)
        || git('status', '--porcelain', '--untracked-files=no')) {
      throw new Error('La preparación de Nuxt requiere un checkout QA limpio y propio.')
    }
    const identity = { ...marker, sha, component: 'nuxt', instance_id: randomUUID().replaceAll('-', '') }
    const pageIdentity = { sha, instance_id: identity.instance_id, launch_id: identity.launch_id }
    addPluginTemplate({
      filename: 'projectapp-qa-admission.client.mjs',
      mode: 'client',
      getContents: () => [
        "import { defineNuxtPlugin } from '#app'",
        "import { installPreparedPlatformSession } from '~/qa/prepared-platform-session.js'",
        'export default defineNuxtPlugin((nuxtApp) => {',
        '  installPreparedPlatformSession(nuxtApp)',
        '  if (!window.__projectappQaAdmission) window.__projectappQaAdmission = Object.freeze(' + JSON.stringify(pageIdentity) + ')',
        '})',
      ].join('\n'),
    })
    const browserCode = readFileSync(join(nuxt.options.rootDir, 'qa', 'admission-browser.js'), 'utf8')
    addDevServerHandler({
      route: prefix,
      handler: defineEventHandler((event) => {
        if (getRequestHeader(event, 'host') !== new URL(marker.origin).host) {
          throw createError({ statusCode: 404 })
        }
        if (event.method !== 'GET' && event.method !== 'HEAD') throw createError({ statusCode: 405 })
        setResponseHeader(event, 'Cache-Control', 'no-store')
        setResponseHeader(event, 'X-Content-Type-Options', 'nosniff')

        const pathname = getRequestURL(event).pathname
        const path = pathname.startsWith(prefix) ? pathname.slice(prefix.length) : pathname
        if (path === '/identity') {
          if (git('rev-parse', 'HEAD') !== sha || git('status', '--porcelain', '--untracked-files=no')) {
            throw createError({ statusCode: 409, statusMessage: 'QA Nuxt checkout changed' })
          }
          return identity
        }
        if (path === '/client.js') {
          setResponseHeader(event, 'Content-Type', 'text/javascript; charset=utf-8')
          return browserCode
        }
        if (path && path !== '/') throw createError({ statusCode: 404 })
        const nonce = randomBytes(16).toString('base64')
        setResponseHeader(event, 'Content-Type', 'text/html; charset=utf-8')
        setResponseHeader(event, 'Content-Security-Policy',
          "default-src 'none'; script-src 'nonce-" + nonce + "'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        return page(nonce)
      }),
    })
  },
})
