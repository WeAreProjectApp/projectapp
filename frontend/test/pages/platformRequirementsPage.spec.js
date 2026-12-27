import { mount } from '@vue/test-utils'
import { reactive } from 'vue'

global.definePageMeta = jest.fn()
const RequirementsPage = require('~/pages/platform/projects/[id]/requirements.vue').default

const mockAuth = { isAuthenticated: true, accessToken: '', isClient: true }
const mockFeatures = { routeAllowed: jest.fn() }
const mockProjects = { currentProject: null }
const history = { replace: jest.fn() }
jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => mockAuth }))
jest.mock('~/stores/platform-features', () => ({ usePlatformFeaturesStore: () => mockFeatures }))
jest.mock('~/stores/platform-projects', () => ({ usePlatformProjectsStore: () => mockProjects }))
jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: () => ({}) }))

const token = claims => `x.${btoa(JSON.stringify(claims))}.x`
let wrapper
function render(claims, query = {}) {
  mockAuth.accessToken = token(claims)
  const route = reactive({ params: { id: '5' }, query })
  Object.assign(global, {
    useRoute: () => route, useRouter: () => ({ options: { history } }), useLocalePath: () => to => `/es-co${to.path ? `${to.path}?${new URLSearchParams(to.query)}` : to}`, useI18n: () => ({ t: key => key }), useHead: jest.fn(),
  })
  wrapper = mount(RequirementsPage, { global: { stubs: {
    ProjectShell: { template: '<main><slot /></main>' },
    ProjectRequirements: { name: 'ProjectRequirements', props: ['api', 'personal', 'focus', 'linkOf', 'reportOf'], template: '<i />' },
  } } })
  return wrapper.getComponent({ name: 'ProjectRequirements' }).props()
}
beforeEach(() => {
  mockAuth.isClient = true
  mockFeatures.routeAllowed.mockReturnValue(true)
  mockProjects.currentProject = { id: 5, status: 'development' }
})
afterEach(() => wrapper.unmount())

it('opens the requirement of a shared link', () => {
  expect(render({ user_id: 1 }, { caso: '12-REQ-002' }).focus).toBe('12-REQ-002')
})

// Con un caso en la dirección, la página no recupera otra posición al volver.
it.each([[{ caso: '12-REQ-002' }, false], [{}, true]])('with %j lets the usual position apply: %s', (query, usual) => {
  render({ user_id: 1 }, query)
  const [{ scrollToTop }] = global.definePageMeta.mock.lastCall
  expect(scrollToTop({ query })).toBe(usual)
})

it('builds links to the same page', () => {
  expect(render({ user_id: 1 }).linkOf('12-REQ-002')).toBe('http://localhost/es-co/platform/projects/5/requirements?caso=12-REQ-002')
})

// Al volver de reportar, la dirección abre otra vez el caso.
it('leaves the requirement in its address', () => {
  render({ user_id: 1 })
  wrapper.getComponent({ name: 'ProjectRequirements' }).vm.$emit('leave', '12-REQ-002')
  expect(history.replace).toHaveBeenCalledWith('/es-co/platform/projects/5/requirements?caso=12-REQ-002')
})

// El reporte llega a «Bugs» con el caso puesto. El entorno de pruebas, sólo mientras el proyecto no se ha entregado.
it.each([
  ['development', '&environment=staging'], ['evolving', '&environment=staging'], ['suspended', '&environment=staging'],
  ['active', ''], ['completed', ''],
])('names the requirement in the report of a project in %s', (status, environment) => {
  mockProjects.currentProject.status = status
  expect(render({ user_id: 1 }).reportOf('REQ-002 · Reservar')).toBe(`/es-co/platform/projects/5/bugs?title=REQ-002+%C2%B7+Reservar${environment}`)
})

it.each([['the team', false, true], ['a client without that section', true, false]])('offers no report to %s', (_who, isClient, allowed) => {
  mockAuth.isClient = isClient
  mockFeatures.routeAllowed.mockReturnValue(allowed)
  expect(render({ user_id: 1 }).reportOf).toBeNull()
})

it.each([[{ user_id: 1 }, true], [{ user_id: 1, impersonated_by: 9 }, false]])('knows whose session %j is', (claims, own) => {
  expect(render(claims).personal).toBe(own)
})
