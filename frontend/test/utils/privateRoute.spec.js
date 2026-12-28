import { isPrivateRoute } from '~/utils/privateRoute'

it.each([
  '/panel', '/es-co/panel/proposals/1/edit', '/es-co/platform/login', '/en-us/Proposal/4b1f', '/es-co/diagnostic/7c2e',
  '/es-co/secure-link/view', '/auth/linkedin/callback', '/en-us/additional-modules/share/9d3a',
  '/es-co/proposals/4b1f', '/pt-br/platform/login',
])('%s is private', (path) => {
  expect(isPrivateRoute(path)).toBe(true)
})

// Una palabra parecida más adentro de la dirección no vuelve privada a una página del sitio.
it.each([
  '/', '/es-co', '/es-co/blog/panel-de-control', '/en-us/blog/platform-teams', '/es-co/portfolio-works/diagnostico', '/es-co/additional-modules',
  '/es-co/authors', '/es-co/lk/panel',
])('%s is public', (path) => {
  expect(isPrivateRoute(path)).toBe(false)
})
