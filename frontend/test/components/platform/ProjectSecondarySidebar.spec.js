import { mount } from '@vue/test-utils'
import ProjectSecondarySidebar from '~/components/platform/projects/ProjectSecondarySidebar.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const mockProjects = { currentProject: null }
const mockFeatures = { routeAllowed: jest.fn() }
jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => ({ isAdmin: false, isClient: true }) }))
jest.mock('~/stores/platform-projects', () => ({ usePlatformProjectsStore: () => mockProjects }))
jest.mock('~/stores/platform-features', () => ({ usePlatformFeaturesStore: () => mockFeatures }))

let wrapper
function links(project) {
  mockProjects.currentProject = project
  wrapper = mount(ProjectSecondarySidebar, {
    props: { projectId: 5 }, global: { stubs: { NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  return wrapper.findAll('a').map(link => link.attributes('href'))
}
const REQUIREMENTS = '/es-co/platform/projects/5/requirements'

beforeEach(() => {
  global.useI18n = () => outlineI18n()
  global.useLocalePath = () => path => `/es-co${path}`
  global.useRoute = () => ({ path: REQUIREMENTS })
  mockFeatures.routeAllowed.mockReturnValue(true)
})
afterEach(() => {
  wrapper.unmount()
  for (const name of ['useI18n', 'useLocalePath', 'useRoute']) delete global[name]
})

// El menú aparece junto a Entregas, y sólo si hay algo que ver.
it('offers the discovery next to the deliveries', () => {
  const found = links({ id: 5, can_view_discovery: true })
  expect(found[2]).toBe(REQUIREMENTS)
  expect(wrapper.text()).toContain('Levantamiento')
})

it.each([
  ['a private discovery', { id: 5, can_view_discovery: false }], ['another project', { id: 6, can_view_discovery: true }],
  ['a project still loading', null],
])('hides it for %s', (_case, project) => {
  const found = links(project)
  expect(found).toContain('/es-co/platform/projects/5/delivery')
  expect(found).not.toContain(REQUIREMENTS)
})

it('hides it when the module is off', () => {
  mockFeatures.routeAllowed.mockImplementation(path => path !== REQUIREMENTS)
  const found = links({ id: 5, can_view_discovery: true })
  expect(found).toContain('/es-co/platform/projects/5/delivery')
  expect(found).not.toContain(REQUIREMENTS)
})
