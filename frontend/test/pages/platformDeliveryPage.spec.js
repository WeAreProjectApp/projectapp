import { mount } from '@vue/test-utils'
import { reactive } from 'vue'

global.definePageMeta = jest.fn()
const DeliveryPage = require('~/pages/platform/projects/[id]/delivery.vue').default

const mockAuth = { isAuthenticated: true, accessToken: '', isClient: true }
const mockFeatures = { routeAllowed: jest.fn() }
const mockProjects = { currentProject: null }
const history = { replace: jest.fn() }
jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => mockAuth }))
jest.mock('~/stores/platform-features', () => ({ usePlatformFeaturesStore: () => mockFeatures }))
jest.mock('~/stores/platform-projects', () => ({ usePlatformProjectsStore: () => mockProjects }))
jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: () => ({}) }))

const PAGE = '/es-co/platform/projects/5/delivery'
const token = claims => `x.${btoa(JSON.stringify(claims))}.x`
const row = { key: '12-REQ-002', title: 'Reservar un libro', delivery: { requirement_id: 21 } }
let wrapper
function render(claims = { user_id: 1 }, query = {}) {
  mockAuth.accessToken = token(claims)
  const route = reactive({ params: { id: '5' }, query })
  Object.assign(global, {
    useRoute: () => route, useRouter: () => ({ options: { history } }), useI18n: () => ({ t: key => key }), useHead: jest.fn(),
    useLocalePath: () => to => `/es-co${to.path ? `${to.path}?${new URLSearchParams(to.query)}` : to}`,
  })
  wrapper = mount(DeliveryPage, { global: { stubs: {
    ProjectShell: { template: '<main><slot /></main>' },
    ProjectDeliveries: { name: 'ProjectDeliveries', props: ['projectId', 'api', 'personal', 'focus', 'place', 'stage', 'linkOf', 'reportOf'], template: '<i />' },
  } } })
  return wrapper.getComponent({ name: 'ProjectDeliveries' }).props()
}
beforeEach(() => {
  mockAuth.isClient = true
  mockFeatures.routeAllowed.mockReturnValue(true)
  mockProjects.currentProject = { id: 5, status: 'development' }
})
afterEach(() => wrapper?.unmount())

// Un enlace nombra el caso, la campana sólo su lugar, y un correo de varios casos su etapa.
it.each([
  [{ caso: '12-REQ-002' }, { focus: '12-REQ-002', place: null, stage: null }], [{ place: '21' }, { focus: '', place: 21, stage: null }],
  [{ stage: '3' }, { focus: '', place: null, stage: 3 }], [{}, { focus: '', place: null, stage: null }],
])('opens what the address asks for: %j', (query, asked) => {
  expect(render(undefined, query)).toMatchObject(asked)
})

// Con un caso en la dirección, la página no recupera otra posición al volver.
it.each([[{ caso: '12-REQ-002' }, false], [{ place: '21' }, false], [{}, true]])('with %j lets the usual position apply: %s', (query, usual) => {
  render()
  expect(global.definePageMeta.mock.lastCall[0].scrollToTop({ query })).toBe(usual)
})

it('shares the address of a case', () => {
  expect(render().linkOf('12-REQ-002')).toBe(`http://localhost${PAGE}?caso=12-REQ-002`)
})

// Al volver de reportar, la dirección abre otra vez el caso.
it('leaves the case in its address', () => {
  render()
  wrapper.getComponent({ name: 'ProjectDeliveries' }).vm.$emit('leave', '12-REQ-002')
  expect(history.replace).toHaveBeenCalledWith(`${PAGE}?caso=12-REQ-002`)
})

// El reporte llega a «Bugs» con el caso puesto. El entorno de pruebas, sólo mientras el proyecto no se ha entregado.
it.each([['development', '&environment=staging'], ['suspended', '&environment=staging'], ['active', ''], ['completed', '']])('names the case in the report of a project in %s', (status, environment) => {
  mockProjects.currentProject.status = status
  expect(render().reportOf(row)).toBe(`/es-co/platform/projects/5/bugs?from_req=21&title=Reservar+un+libro${environment}`)
})

it.each([['the team', false, true], ['a client without that section', true, false]])('offers no report to %s', (_who, isClient, allowed) => {
  mockAuth.isClient = isClient
  mockFeatures.routeAllowed.mockReturnValue(allowed)
  expect(render().reportOf).toBeNull()
})

it.each([['his own', { user_id: 1 }, true], ['a borrowed', { user_id: 1, impersonated_by: 9 }, false]])('%s session shows passwords: %s', (_whose, claims, personal) => {
  expect(render(claims).personal).toBe(personal)
})
