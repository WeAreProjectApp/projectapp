import { mount } from '@vue/test-utils'
import PlatformGuide from '~/components/platform/PlatformGuide.vue'

const mockAuth = { user: { user_id: 7 } }
jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => mockAuth }))

const LINES = [{ text: 'Abre un caso.' }, { name: 'Qué contar:', text: 'qué pasó.' }]
let wrapper
function render(props = {}) {
  wrapper?.unmount()
  wrapper = mount(PlatformGuide, { props: { name: 'requirements', title: 'Cómo revisar un caso', lines: LINES, ...props } })
}
const open = () => wrapper.get('button').attributes('aria-expanded')

beforeEach(() => { localStorage.clear(); mockAuth.user = { user_id: 7 } })
afterEach(() => { jest.restoreAllMocks(); wrapper.unmount(); wrapper = null })

it('opens the first time with its lines in order', () => {
  render({ numbered: true })
  expect(open()).toBe('true')
  expect(wrapper.get('h3').text()).toBe('Cómo revisar un caso')
  expect(wrapper.findAll('ol > li').map(line => line.text())).toEqual(['Abre un caso.', 'Qué contar: qué pasó.'])
})

// Quien la cierra no la vuelve a encontrar abierta. Otra persona en el mismo equipo, sí.
it('stays closed for whoever closed it', async () => {
  render()
  await wrapper.get('button').trigger('click')
  render()
  const again = open()
  mockAuth.user = { user_id: 8 }
  render()
  expect([again, open()]).toEqual(['false', 'true'])
})

it('remembers each guide apart', async () => {
  render()
  await wrapper.get('button').trigger('click')
  render({ name: 'reports' })
  expect(open()).toBe('true')
})

it('opens again when somebody asks for it', async () => {
  localStorage.setItem('platform_guide_closed:requirements:7', '1')
  render()
  await wrapper.get('button').trigger('click')
  render()
  expect(open()).toBe('true')
})

it('works in a browser without storage', async () => {
  jest.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('denied') })
  jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('denied') })
  render()
  await wrapper.get('button').trigger('click')
  expect(open()).toBe('false')
})
