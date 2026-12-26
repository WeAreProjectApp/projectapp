import { flushPromises, mount } from '@vue/test-utils'
import ProposalRequirementOutline from '~/components/panel/proposal/ProposalRequirementOutline.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import RequirementTestDataEditor from '~/components/panel/proposal/RequirementTestDataEditor.vue'
import { datum, library, outlineI18n, requirement } from '../../../helpers/requirementOutline'

const mockGet = jest.fn()
const mockPost = jest.fn()
const mockNotify = { error: jest.fn(), success: jest.fn() }
jest.mock('~/stores/services/request_http', () => ({
  get_request: (...args) => mockGet(...args), create_request: (...args) => mockPost(...args),
}))
jest.mock('~/composables/usePanelNotify', () => ({ usePanelNotify: () => mockNotify }))

const BASE = 'proposals/12/requirements-discovery/'
let wrapper
let team
let client

async function render(props = {}) {
  mockGet.mockImplementation(async url => ({ data: url.includes('view=client') ? client : team }))
  wrapper = mount(ProposalRequirementOutline, {
    props: { proposalId: 12, ...props },
    global: { stubs: { ConfirmModal: { name: 'ConfirmModal', props: ['modelValue', 'message'], emits: ['confirm', 'cancel'], template: '<i />' }, RequirementTestDataEditor: true } },
  })
  await flushPromises()
}
const press = async (testId) => { await wrapper.get(`[data-testid="${testId}"]`).trigger('click'); await flushPromises() }
const access = extra => ({ ...library().client_visibility, ...extra })
const editor = () => wrapper.findComponent(RequirementTestDataEditor)
const openFirst = () => wrapper.get('[data-testid="requirement-toggle"]').trigger('click')

beforeEach(() => {
  jest.resetAllMocks()
  global.useI18n = () => outlineI18n()
  team = library()
  client = library({ count: 2, general: [], requirements: library().requirements.slice(0, 2) })
  mockPost.mockResolvedValue({ data: {} })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Antes de mostrarlo se dice quién lo verá, cuánto y que los cambios son inmediatos.
it('confirms what the client will read', async () => {
  await render()
  await press('requirement-share')
  const modal = wrapper.findComponent({ name: 'ConfirmModal' })
  expect(modal.props('message')).toBe('Nora Gil verá en Plataforma 2 casos y 2 datos de prueba. También verá cada cambio en cuanto lo guardes.')
  expect(mockPost).not.toHaveBeenCalled()
  mockPost.mockResolvedValue({ data: access({ shared: true }) })
  modal.vm.$emit('confirm')
  await flushPromises()
  expect(mockPost).toHaveBeenCalledWith(`${BASE}visibility/`, { shared: true })
  expect(wrapper.get('[data-testid="requirement-share-state"]').text()).toContain('Nora Gil lo ve en «Biblioteca del Parque»')
})

it('changes nothing when the question is cancelled', async () => {
  await render()
  await press('requirement-share')
  wrapper.findComponent({ name: 'ConfirmModal' }).vm.$emit('cancel')
  await flushPromises()
  expect(mockPost).not.toHaveBeenCalled()
  expect(wrapper.get('[data-testid="requirement-share-state"]').text()).toBe('Sólo lo ve el equipo.')
})

it('hides the discovery at once', async () => {
  team = library({ client_visibility: access({ shared: true, client_reads_project: true }) })
  await render()
  mockPost.mockResolvedValue({ data: access() })
  await press('requirement-share')
  expect(mockPost).toHaveBeenCalledWith(`${BASE}visibility/`, { shared: false })
  expect(wrapper.get('[data-testid="requirement-share-state"]').text()).toBe('Sólo lo ve el equipo.')
})

it('explains why it cannot be shared yet', async () => {
  team = library({ client_visibility: access({ can_share: false, reason: 'no_project', client: null, project: null }) })
  await render()
  expect(wrapper.get('[data-testid="requirement-share"]').attributes('disabled')).toBe('')
  expect(wrapper.get('[data-testid="requirement-share-state"]').text()).toBe('Podrás mostrarlo cuando la propuesta tenga un proyecto.')
})

// El proyecto pasó a otro cliente y la propuesta se quedó con el suyo: los 2 interruptores se apagan y dice por qué.
it('explains that the proposal belongs to another client', async () => {
  team = library({ client_visibility: access({ can_share: false, reason: 'other_client' }) })
  await render()
  expect(wrapper.get('[data-testid="requirement-share"]').attributes('disabled')).toBe('')
  expect(wrapper.get('[data-testid="requirement-client-view"]').attributes('disabled')).toBe('')
  expect(wrapper.get('[data-testid="requirement-share-state"]').text()).toBe(
    'Esta propuesta es de otro cliente: el del proyecto no la ve. Los datos generales y los de una categoría son del proyecto: ésos sí puede verlos cuando se le muestre una fase suya.')
})

// Con otra fase a la vista, el cliente ya puede leer lo general y lo de cada categoría: se dice aquí y al editarlos.
it('warns that the client already reads the data of the project', async () => {
  team = library({ client_visibility: access({ client_reads_project: true }) })
  await render()
  expect(wrapper.get('[data-testid="requirement-share-state"]').text()).toBe(
    'Este levantamiento sólo lo ve el equipo. Los datos generales y los de una categoría son del proyecto: el cliente ya puede verlos, porque se le muestra otra fase.')
  await wrapper.get('button[aria-label="Editar datos de prueba de Lector"]').trigger('click')
  expect(editor().props('live')).toBe(true)
})

// Los datos de un caso siguen a su propuesta: si no se muestra, el editor no avisa de más.
it('keeps the data of a private requirement private', async () => {
  team = library({ client_visibility: access({ client_reads_project: true }) })
  await render()
  await openFirst()
  await press('requirement-edit-case')
  expect(editor().props('live')).toBe(false)
})

// Lo de una categoría interna nunca le llega al cliente: ahí tampoco se avisa.
it('does not warn about an internal category', async () => {
  team = library({ client_visibility: access({ shared: true, client_reads_project: true }) })
  await render()
  await wrapper.get('[data-testid="requirement-group-by"]').setValue('modulos')
  await wrapper.get('button[aria-label="Agregar datos de prueba a Catálogo"]').trigger('click')
  expect(editor().props('live')).toBe(false)
})

// La vista del cliente es otra lectura del servidor y no ofrece editar.
it('reads as the client before sharing', async () => {
  await render()
  await press('requirement-client-view')
  expect(mockGet).toHaveBeenLastCalledWith(`${BASE}outline/?view=client`)
  expect(wrapper.findComponent(RequirementOutline).props('outline')).toEqual(client)
  expect(wrapper.find('[data-testid="requirement-edit-level"]').exists()).toBe(false)
  expect(wrapper.find('[data-testid="requirement-add-level"]').exists()).toBe(false)
})

it('edits the data of a level', async () => {
  await render()
  await wrapper.get('button[aria-label="Editar datos de prueba de Lector"]').trigger('click')
  expect(editor().props()).toMatchObject({
    target: { category: 'roles', subcategory: 'lector' }, name: 'Lector', etag: 'v1', live: false,
    entries: team.dimensions[0].subcategories[0].test_data,
  })
})

it('adds data to a level that has none', async () => {
  await render()
  await wrapper.get('button[aria-label="Agregar datos de prueba a Bibliotecario"]').trigger('click')
  expect(editor().props()).toMatchObject({ target: { category: 'roles', subcategory: 'bibliotecario' }, entries: [] })
})

it('edits the data of a requirement', async () => {
  await render()
  await openFirst()
  await press('requirement-edit-case')
  expect(editor().props()).toMatchObject({ target: { req_id: 'REQ-001' }, name: 'REQ-001', fromText: false })
})

it('adds data to a requirement that has none', async () => {
  await render()
  await wrapper.get('[data-requirement="12-REQ-002"] [data-testid="requirement-toggle"]').trigger('click')
  await wrapper.get('button[aria-label="Agregar datos de prueba a REQ-002"]').trigger('click')
  expect(editor().props()).toMatchObject({ target: { req_id: 'REQ-002' }, entries: [], fromText: false })
})

// Tras guardar se relee todo: las huellas, los avisos y lo heredado cambian juntos.
it('reads again after saving', async () => {
  await render()
  await press('requirement-edit-level')
  team = library({ test_data_etag: 'v2' })
  await editor().props('save')({ if_match: 'v1' })
  await flushPromises()
  expect(mockPost).toHaveBeenCalledWith(`${BASE}test-data/`, { if_match: 'v1' })
  expect(editor().props('etag')).toBe('v2')
})

it('brings the current level after a conflict', async () => {
  await render()
  await wrapper.get('button[aria-label="Editar datos de prueba de Lector"]').trigger('click')
  team.dimensions[0].subcategories[0].test_data = [datum('n1', 'Cuenta', 'Nueva')]
  team.test_data_etag = 'v3'
  expect(await editor().props('reload')()).toEqual({ entries: [datum('n1', 'Cuenta', 'Nueva')], etag: 'v3' })
})

// Con datos en dos sitios se dice cuáles mandan, se ven los otros y se pueden recuperar.
it('recovers the data of the text', async () => {
  const row = requirement('REQ-001', 'Buscar', { test_data: [datum('d1', 'Cuenta', 'Ana')], test_data_source: 'saved',
    test_data_in_text: [datum('t1', 'Cuenta', 'Leo')], categories: [{ category: 'roles', subcategory: 'lector' }] })
  team = library({ requirements: [row, ...library().requirements.slice(1)] })
  await render()
  await openFirst()
  const both = wrapper.get('[data-testid="requirement-two-sources"]')
  await both.findAll('button')[0].trigger('click')
  expect(both.text()).toContain('Leo')
  await press('requirement-reset')
  expect(mockPost).toHaveBeenCalledWith(`${BASE}test-data/`, expect.objectContaining({ if_match: 'v1', changes: [{ req_id: 'REQ-001', mode: 'reset' }] }))
})

it('lists what is worth tidying up', async () => {
  team = library({ notices: [{ rule: 'test_data_repeated', message: '«ana@example.test» está en 2 casos.', requirement_ids: ['REQ-001', 'REQ-002'] }] })
  await render()
  expect(wrapper.get('[data-testid="requirement-notices"]').text()).toContain('REQ-001 · REQ-002')
})

it('leads an empty discovery to its categories', async () => {
  team = library({ count: 0 })
  await render()
  await press('requirement-prepare')
  expect(wrapper.emitted('classify')).toHaveLength(1)
})

it('recovers from a failed request', async () => {
  mockGet.mockRejectedValueOnce(new Error('sin red'))
  wrapper = mount(ProposalRequirementOutline, { props: { proposalId: 12 } })
  await flushPromises()
  mockGet.mockResolvedValue({ data: team })
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(wrapper.findComponent(RequirementOutline).exists()).toBe(true)
})

it('reports a change of visibility that failed', async () => {
  team = library({ client_visibility: access({ shared: true }) })
  await render()
  mockPost.mockRejectedValue({ response: { status: 400, data: { detail: 'No disponible.' } } })
  await press('requirement-share')
  expect(mockNotify.error).toHaveBeenCalledWith({ title: 'No se pudo cambiar quién ve el levantamiento.', detail: 'No disponible.' })
})
