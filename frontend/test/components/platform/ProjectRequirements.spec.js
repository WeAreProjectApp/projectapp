import { flushPromises, mount } from '@vue/test-utils'
import ProjectRequirements from '~/components/platform/requirements/ProjectRequirements.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import { library, outlineI18n } from '../../helpers/requirementOutline'

const api = { read: jest.fn(), reveal: jest.fn() }
let wrapper
async function render(props = {}) {
  wrapper = mount(ProjectRequirements, { props: { api, personal: true, ...props } })
  await flushPromises()
}
beforeEach(() => {
  jest.resetAllMocks()
  global.useI18n = () => outlineI18n()
  Element.prototype.scrollIntoView = jest.fn()
  api.read.mockResolvedValue(library())
})
afterEach(() => { wrapper.unmount(); delete global.useI18n })

it('announces that it is loading', () => {
  api.read.mockReturnValue(new Promise(() => {}))
  wrapper = mount(ProjectRequirements, { props: { api } })
  expect(wrapper.get('[role="status"]').text()).toBe('Cargando el levantamiento…')
})

it('shows what the team shares', async () => {
  await render({ focus: '12-REQ-001' })
  expect(wrapper.get('h2').text()).toBe('Levantamiento de requerimientos')
  expect(wrapper.findComponent(RequirementOutline).props()).toMatchObject({ focus: '12-REQ-001', reveal: api.reveal })
})

// Quien entra en nombre del cliente lee, pero no destapa contraseñas.
it('withholds passwords from a borrowed session', async () => {
  await render({ personal: false })
  expect(wrapper.text()).toContain('Buscar un libro')
  expect(wrapper.findComponent(RequirementOutline).props('reveal')).toBeNull()
})

// Sin nada que ver no se ofrece reintentar; con un fallo de red, sí.
it('does not blame the network for a private discovery', async () => {
  api.read.mockRejectedValue({ response: { status: 404 } })
  await render()
  expect(wrapper.get('[data-testid="project-requirements-unavailable"]').text()).toContain('no está disponible')
  expect(wrapper.find('button').exists()).toBe(false)
})

it('recovers from a failed request', async () => {
  api.read.mockRejectedValueOnce(new Error('sin red'))
  await render()
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(wrapper.findComponent(RequirementOutline).exists()).toBe(true)
})
