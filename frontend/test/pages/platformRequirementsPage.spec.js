import { mount } from '@vue/test-utils'
import { reactive } from 'vue'

global.definePageMeta = jest.fn()
const RequirementsPage = require('~/pages/platform/projects/[id]/requirements.vue').default

const mockAuth = { isAuthenticated: true, accessToken: '' }
jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => mockAuth }))
jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: () => ({}) }))

const token = claims => `x.${btoa(JSON.stringify(claims))}.x`
let wrapper
function render(claims, query = {}) {
  mockAuth.accessToken = token(claims)
  const route = reactive({ params: { id: '5' }, query })
  Object.assign(global, {
    useRoute: () => route, useLocalePath: () => path => `/es-co${path}`, useI18n: () => ({ t: key => key }), useHead: jest.fn(),
  })
  wrapper = mount(RequirementsPage, { global: { stubs: {
    ProjectShell: { template: '<main><slot /></main>' },
    ProjectRequirements: { name: 'ProjectRequirements', props: ['api', 'personal', 'focus', 'linkOf'], template: '<i />' },
  } } })
  return wrapper.getComponent({ name: 'ProjectRequirements' }).props()
}
afterEach(() => wrapper.unmount())

it('opens the requirement of a shared link', () => {
  expect(render({ user_id: 1 }, { caso: '12-REQ-002' }).focus).toBe('12-REQ-002')
})

it('builds links to the same page', () => {
  expect(render({ user_id: 1 }).linkOf('12-REQ-002')).toBe('http://localhost/es-co/platform/projects/5/requirements?caso=12-REQ-002')
})

it.each([[{ user_id: 1 }, true], [{ user_id: 1, impersonated_by: 9 }, false]])('knows whose session %j is', (claims, own) => {
  expect(render(claims).personal).toBe(own)
})
