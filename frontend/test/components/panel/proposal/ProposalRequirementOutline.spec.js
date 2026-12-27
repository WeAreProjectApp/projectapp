import { flushPromises, mount } from '@vue/test-utils'
import ProposalRequirementOutline from '~/components/panel/proposal/ProposalRequirementOutline.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import RequirementCaseEditor from '~/components/panel/proposal/RequirementCaseEditor.vue'
import RequirementTestDataEditor from '~/components/panel/proposal/RequirementTestDataEditor.vue'
import RequirementUsedDataEditor from '~/components/panel/proposal/RequirementUsedDataEditor.vue'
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

async function render(props = {}, attachTo = undefined) {
  mockGet.mockImplementation(async url => ({ data: url.includes('view=client') ? client : team }))
  wrapper = mount(ProposalRequirementOutline, {
    props: { proposalId: 12, ...props }, attachTo,
    global: { stubs: { ConfirmModal: { name: 'ConfirmModal', props: ['modelValue', 'message'], emits: ['confirm', 'cancel'], template: '<i />' }, RequirementTestDataEditor: true, RequirementCaseEditor: true, RequirementUsedDataEditor: true } },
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
  team = library({ client_visibility: access({ shared: true }) })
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
  expect(editor().props()).toMatchObject({ target: { req_id: 'REQ-001' }, name: 'REQ-001' })
})

it('adds data to a requirement that has none', async () => {
  await render()
  await wrapper.get('[data-requirement="12-REQ-002"] [data-testid="requirement-toggle"]').trigger('click')
  await wrapper.get('button[aria-label="Agregar datos de prueba a REQ-002"]').trigger('click')
  expect(editor().props()).toMatchObject({ target: { req_id: 'REQ-002' }, entries: [] })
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

const answers = (...bodies) => bodies.forEach(body => mockPost.mockImplementationOnce(body.status
  ? () => Promise.reject({ response: { status: body.status, data: body.data } }) : async () => ({ data: body })))
const sent = () => mockPost.mock.calls.map(([url, body]) => ({ url, ...body, request_id: undefined }))
const writer = () => wrapper.findComponent(RequirementCaseEditor)

// Un caso se edita con sus campos, y al guardar se relee todo.
it('writes the text of a requirement', async () => {
  await render()
  await openFirst()
  await press('requirement-edit-text')
  expect(writer().props('requirement')).toEqual(team.requirements[0])
  team = library({ test_data_etag: 'v2' })
  await writer().props('save')({ request_id: 'r1', changes: [] })
  expect(mockPost).toHaveBeenCalledWith(`${BASE}cases/`, { request_id: 'r1', changes: [] })
  writer().vm.$emit('saved', { added: [] })
  await flushPromises()
  expect(writer().exists()).toBe(false)
})

// Un caso nuevo nace clasificado, debajo de los de su grupo, y la página lleva hasta él.
it('creates a requirement inside its group', async () => {
  await render()
  await wrapper.get('button[aria-label="Nuevo caso en Lector"]').trigger('click')
  expect(writer().props()).toMatchObject({
    requirement: null, placeName: 'Lector',
    place: { after: 'REQ-002', categories: [{ category: 'roles', subcategory: 'lector' }] },
  })
  writer().vm.$emit('saved', { added: ['REQ-002'] })
  await flushPromises()
  expect(wrapper.get('[data-requirement="12-REQ-002"] [data-testid="requirement-toggle"]').attributes('aria-expanded')).toBe('true')
})

// Subir un caso lo deja justo antes del que tiene encima en su grupo.
it('moves a requirement above its neighbour', async () => {
  await render()
  await wrapper.get('[data-requirement="12-REQ-002"] [data-testid="requirement-toggle"]').trigger('click')
  await wrapper.get('button[aria-label="Subir REQ-002"]').trigger('click')
  await flushPromises()
  expect(sent()).toEqual([{ url: `${BASE}cases/`, changes: [{ mode: 'move', code: 'REQ-002', before: 'REQ-001' }], request_id: undefined }])
  expect(wrapper.get('button[aria-label="Bajar REQ-002"]').attributes('disabled')).toBe('')
})

// Retirar dice antes qué se va con el caso, y sólo entonces lo quita.
it('says what leaves with a requirement', async () => {
  await render()
  await openFirst()
  answers({ status: 409, data: { code: 'cases_confirmation_required', preview_hash: 'h1', preview: { withdrawn: [{ req_id: 'REQ-001', test_data: 2 }] } } })
  await press('requirement-withdraw')
  const modal = wrapper.findComponent({ name: 'ConfirmModal' })
  expect(modal.props('message')).toBe('«Buscar un libro» sale del levantamiento, con sus 2 datos de prueba. No se puede deshacer.')
  modal.vm.$emit('confirm')
  await flushPromises()
  expect(sent()[1]).toMatchObject({ confirm: true, preview_hash: 'h1', changes: [{ mode: 'withdraw', code: 'REQ-001', if_match: 'e-REQ-001' }] })
})

// El botón que se pulsó se va con su caso: el teclado sigue en el de al lado, sin abrirlo. Si no queda ninguno, en «Nuevo caso».
it.each([
  ['the next one', ['12-REQ-001', '12-REQ-002'], '[data-requirement="12-REQ-002"] [data-testid="requirement-toggle"]'],
  ['the previous one', ['12-REQ-002', '12-REQ-001'], '[data-requirement="12-REQ-002"] [data-testid="requirement-toggle"]'],
  ['the button for a new one', ['12-REQ-001'], '[data-testid="requirement-new-case"]'],
])('leaves the keyboard on %s', async (_name, group, place) => {
  const groupOf = keys => Object.assign(library().dimensions[0].subcategories[0], { requirements: keys })
  const withGroup = keys => { const found = library(); found.dimensions[0].subcategories[0] = groupOf(keys); return found }
  team = withGroup(group)
  await render({}, document.body)
  await wrapper.get('[data-requirement="12-REQ-001"] [data-testid="requirement-toggle"]').trigger('click')
  answers({ status: 409, data: { code: 'cases_confirmation_required', preview_hash: 'h1', preview: { withdrawn: [{ req_id: 'REQ-001', test_data: 0 }] } } })
  await press('requirement-withdraw')
  team = withGroup(group.filter(key => key !== '12-REQ-001'))
  wrapper.findComponent({ name: 'ConfirmModal' }).vm.$emit('confirm')
  await flushPromises()
  expect(document.activeElement).toBe(wrapper.get(place).element)
  expect(wrapper.find('[data-testid="requirement-toggle"][aria-expanded="true"]').exists()).toBe(false)
})

// Con la firma puesta no hay cómo cambiar un caso, y se dice por qué. Los datos siguen abiertos.
it('closes the text of a signed discovery', async () => {
  team = library({ text_locked: true })
  await render()
  await openFirst()
  expect(wrapper.get('[data-testid="requirement-signed"]').text()).toContain('firmado o anexo')
  expect(['requirement-new-case', 'requirement-new-in-node', 'requirement-case-tools'].filter(id => wrapper.find(`[data-testid="${id}"]`).exists())).toEqual([])
  expect(wrapper.find('[data-testid="requirement-edit-case"]').exists()).toBe(true)
  await press('requirement-open-document')
  expect(wrapper.emitted('document')).toHaveLength(1)
})

// Un caso a medias dice qué le falta, ahí mismo. Es cosa del equipo.
it.each([
  [['workflows'], 'Le faltan los pasos.'], [['description'], 'Le falta la descripción.'],
  [['description', 'workflows', 'expected_result'], 'Le faltan la descripción, los pasos y el resultado esperado.'],
])('says what a requirement lacks: %j', async (missing, text) => {
  team = library({ requirements: [requirement('REQ-001', 'Buscar', { missing, categories: [{ category: 'roles', subcategory: 'lector' }] }), ...library().requirements.slice(1)] })
  await render()
  await openFirst()
  expect(wrapper.get('[data-testid="requirement-missing"]').text()).toBe(text)
  await press('requirement-client-view')
  expect(wrapper.find('[data-testid="requirement-missing"]').exists()).toBe(false)
})

it('chooses the data that a requirement uses', async () => {
  await render()
  await openFirst()
  await wrapper.get('button[aria-label="Elegir los datos que usa REQ-001"]').trigger('click')
  expect(wrapper.findComponent(RequirementUsedDataEditor).props('requirement')).toEqual(team.requirements[0])
})

// Sin datos en ningún nivel de arriba no se ofrece elegir uno.
it('offers no upper data when there are none', async () => {
  team = library({ general: [] })
  team.dimensions[0].subcategories[0].test_data = []
  await render()
  await openFirst()
  expect(wrapper.find('[data-testid="requirement-add-used"]').exists()).toBe(false)
})

// Lo que sólo es del equipo se lee aparte, y el cliente no lo recibe.
it('keeps internal notes apart', async () => {
  team = library({ requirements: [requirement('REQ-001', 'Buscar', { internal_notes: 'Acta del 12', categories: [{ category: 'roles', subcategory: 'lector' }] }), ...library().requirements.slice(1)] })
  await render()
  await openFirst()
  expect(wrapper.get('[data-testid="requirement-internal"]').text()).toContain('Notas internasActa del 12')
  // Without a module of its own, it says where it takes it from.
  expect(wrapper.get('[data-testid="requirement-internal"]').text()).toContain('MóduloMÓDULO 1 · Catálogo, por el lugar donde está')
  await press('requirement-client-view')
  expect(wrapper.find('[data-testid="requirement-internal"]').exists()).toBe(false)
})

// Si la versión anterior escribió algo que aquí no se ve, quien edita lo sabe antes de seguir. El cliente, no.
it('warns about what the previous version wrote', async () => {
  team = library({ previous_version: ['REQ-002', 'los textos que no son casos'] })
  await render()
  expect(wrapper.get('[data-testid="requirement-previous-version"]').text()).toContain(
    'Alguien escribió con la versión anterior del sistema, y aquí todavía no está: REQ-002, los textos que no son casos.')
  await press('requirement-client-view')
  expect(wrapper.find('[data-testid="requirement-previous-version"]').exists()).toBe(false)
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
