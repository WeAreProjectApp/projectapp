/** Each document of the site belongs to one area, public or private, and only the public one loads the tags. */
jest.mock('~/utils/openDocument', () => ({ openDocument: jest.fn() }))

let openDocument
let router
let guards
let hooks

/** Open the site on a page, like a new tab does. The router stays on "/" when that page fails to load. */
function start(path, routerPath = path) {
  window.history.replaceState(null, '', path)
  guards = []
  hooks = []
  router = {
    currentRoute: { value: { path: routerPath } },
    beforeEach: (guard) => { guards.push(guard) },
    afterEach: (hook) => { hooks.push(hook) },
  }
  jest.isolateModules(() => {
    openDocument = require('~/utils/openDocument').openDocument
    require('~/plugins/analytics.client').default()
  })
}

/** Follow a link. As in the real router, the hooks also hear about a visit that a guard stopped. */
function visit(fullPath) {
  const from = router.currentRoute.value
  const to = { path: fullPath.split('?')[0], fullPath }
  const stopped = guards.some((guard) => guard(to, from) === false)
  hooks.forEach((hook) => hook(to, from, stopped ? new Error('aborted') : undefined))
  if (!stopped) router.currentRoute.value = to
}

const tags = () => [...document.scripts].filter((script) => script.src).length

beforeEach(() => {
  // The loaders place their tag next to the first script of the page.
  document.head.innerHTML = '<script></script>'
  global.defineNuxtPlugin = (setup) => setup
  global.useRouter = () => router
})

afterEach(() => {
  document.head.innerHTML = ''
  delete document.referrer
  for (const name of ['defineNuxtPlugin', 'useRouter', 'dataLayer', 'gtag', 'clarity', 'fbq', '_fbq']) delete window[name]
})

// Pasar de una página pública a una privada, o volver, abre un documento nuevo.
it.each([
  ['/es-co', '/es-co/platform'],
  ['/en-us/blog', '/es-co/platform/login?redirect=%2Fes-co%2Fplatform%2Fprojects'],
  ['/es-co/platform/login', '/es-co'],
  ['/es-co/proposal/4b1f', '/es-co/portfolio-works'],
])('goes from %s to %s in a new document', (from, to) => {
  start(from)
  visit(to)
  expect(openDocument.mock.calls).toEqual([[to]])
  expect(router.currentRoute.value.path).toBe(from)
})

// Adentro de la misma zona se sigue sin recargar.
it.each([
  ['/es-co', '/es-co/about-us'],
  ['/es-co/platform/login', '/es-co/platform/projects'],
  ['/es-co/panel', '/es-co/proposal/4b1f'],
  ['/es-co/blog', '/es-co/blog/panel-de-control'],
])('goes from %s to %s without reloading', (from, to) => {
  start(from)
  visit(to)
  expect(openDocument).not.toHaveBeenCalled()
  expect(router.currentRoute.value.path).toBe(to)
})

// Un pase que no llegó a completarse deja la página en su zona.
it('stays in the public area when the private page opens elsewhere', () => {
  start('/es-co')
  visit('/es-co/platform')
  visit('/es-co/about-us')
  expect(openDocument.mock.calls).toEqual([['/es-co/platform']])
  expect(router.currentRoute.value.path).toBe('/es-co/about-us')
})

// Si la página no llegó a cargar, el router se queda en "/": la zona sale de la dirección.
it('keeps a private page private when it fails to load', () => {
  start('/es-co/platform/login', '/')
  visit('/es-co/platform/login')
  expect(openDocument).not.toHaveBeenCalled()
  expect(tags()).toBe(0)
})

it.each(['/es-co/platform/login', '/es-co/Proposal/4b1f', '/auth/linkedin/callback'])('loads no tag on %s', (path) => {
  start(path)
  expect(tags()).toBe(0)
})

// Las etiquetas no se enteran de qué página de este sitio viene la persona. De afuera, sí.
it.each([
  ['http://localhost/es-co/proposal/4b1f', ''],
  ['https://www.google.com/', 'https://www.google.com/'],
])('tells the tags that a visit from %s comes from "%s"', (referrer, told) => {
  Object.defineProperty(document, 'referrer', { value: referrer, configurable: true })
  start('/es-co')
  expect(document.referrer).toBe(told)
})

it('loads each tag once in a public document', () => {
  start('/es-co')
  visit('/es-co/about-us')
  expect(tags()).toBe(4)
})
