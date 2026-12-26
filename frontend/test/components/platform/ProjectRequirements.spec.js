import { flushPromises, mount } from '@vue/test-utils'
import ProjectRequirements from '~/components/platform/requirements/ProjectRequirements.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import { library, outlineI18n } from '../../helpers/requirementOutline'

jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => ({ user: { user_id: 7 } }) }))

const api = { read: jest.fn(), reveal: jest.fn() }
const MATCHES = 'Si todo coincide, aquí no tienes que marcar nada. Tus resultados se registran en «Entregas», cuando el equipo publique una entrega para probar.'
const guide = () => wrapper.get('[data-testid="platform-guide-requirements"]').findAll('li').map(line => line.text())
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

// La guía sólo nombra lo que hay: sus categorías, sus datos y el botón para reportar.
it('explains how to check a requirement', async () => {
  await render({ reportOf: title => `/bugs?title=${title}` })
  expect(guide()).toEqual([
    'Elige por dónde mirar: Roles o Módulos.', 'Abre un caso y usa sus datos de prueba, como la cuenta para entrar.',
    'Sigue los pasos del flujo, si los tiene.', 'Compara lo que ves con el resultado esperado.', MATCHES,
    'Si algo no coincide, pulsa «Reportar un problema» al final del caso.',
  ])
})

it('promises nothing that is not there', async () => {
  const [requirement] = library().requirements
  api.read.mockResolvedValue(library({
    count: 1, general: [], dimensions: [{ key: null, name: null, count: 1, test_data: [], subcategories: [] }],
    requirements: [{ ...requirement, test_data: [] }],
  }))
  await render()
  expect(guide()).toEqual([
    'Abre un caso y lee qué debe hacer.', 'Sigue los pasos del flujo, si los tiene.', 'Compara lo que ves con el resultado esperado.', MATCHES,
  ])
})

it('tells its page which requirement is left', async () => {
  await render()
  wrapper.getComponent(RequirementOutline).vm.$emit('leave', '12-REQ-001')
  expect(wrapper.emitted('leave')).toEqual([['12-REQ-001']])
})

it('recovers from a failed request', async () => {
  api.read.mockRejectedValueOnce(new Error('sin red'))
  await render()
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(wrapper.findComponent(RequirementOutline).exists()).toBe(true)
})
