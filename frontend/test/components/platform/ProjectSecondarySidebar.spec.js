import { mount } from '@vue/test-utils'
import ProjectSecondarySidebar from '~/components/platform/projects/ProjectSecondarySidebar.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const mockFeatures = { routeAllowed: jest.fn() }
jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => ({ isAdmin: false, isClient: true }) }))
jest.mock('~/stores/platform-projects', () => ({ usePlatformProjectsStore: () => ({ currentProject: { id: 5 } }) }))
jest.mock('~/stores/platform-features', () => ({ usePlatformFeaturesStore: () => mockFeatures }))

const DELIVERY = '/es-co/platform/projects/5/delivery'
let wrapper
function links() {
  wrapper = mount(ProjectSecondarySidebar, {
    props: { projectId: 5 }, global: { stubs: { NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  return wrapper.findAll('a').map(link => link.attributes('href'))
}

beforeEach(() => {
  global.useI18n = () => outlineI18n()
  global.useLocalePath = () => path => `/es-co${path}`
  global.useRoute = () => ({ path: DELIVERY })
  mockFeatures.routeAllowed.mockReturnValue(true)
})
afterEach(() => {
  wrapper.unmount()
  for (const name of ['useI18n', 'useLocalePath', 'useRoute']) delete global[name]
})

// Lo acordado se lee y se responde en un solo sitio: el cliente tiene una pestaña, y no dos.
it('has one place for what was agreed', () => {
  const found = links()
  expect(found[1]).toBe(DELIVERY)
  expect(found).not.toContain('/es-co/platform/projects/5/requirements')
  expect(wrapper.text()).not.toContain('Levantamiento')
})

it('hides it when the module is off', () => {
  mockFeatures.routeAllowed.mockImplementation(path => path !== DELIVERY)
  const found = links()
  expect(found).toContain('/es-co/platform/projects/5/ideas')
  expect(found).not.toContain(DELIVERY)
})
