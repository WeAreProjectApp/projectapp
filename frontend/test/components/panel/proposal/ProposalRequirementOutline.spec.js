import { flushPromises, mount } from '@vue/test-utils'
import ProposalRequirementOutline from '~/components/panel/proposal/ProposalRequirementOutline.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import RequirementCaseEditor from '~/components/panel/proposal/RequirementCaseEditor.vue'
import RequirementTestDataEditor from '~/components/panel/proposal/RequirementTestDataEditor.vue'
import RequirementUsedDataEditor from '~/components/panel/proposal/RequirementUsedDataEditor.vue'
import RequirementVersions from '~/components/panel/proposal/RequirementVersions.vue'
import { datum, leftApart, library, outlineI18n, requirement } from '../../../helpers/requirementOutline'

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
    global: { stubs: { ConfirmModal: { name: 'ConfirmModal', props: ['modelValue', 'message'], emits: ['confirm', 'cancel'], template: '<i />' }, RequirementTestDataEditor: true, RequirementCaseEditor: true, RequirementUsedDataEditor: true, RequirementVersions: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  await flushPromises()
}
const press = async (testId) => { await wrapper.get(`[data-testid="${testId}"]`).trigger('click'); await flushPromises() }
/** Where a case is in the deliveries, as the team reads it. */
const place = (status, extra = {}) => ({ requirement_id: 1, stage_id: 3, stage: 'Préstamos', status, version: 1, edition: 1, answer: null, changed: null, locked: status === 'approved', ...extra })
function delivered(...places) {
  const outline = library()
  outline.requirements.forEach((row, index) => { row.delivery = places[index] || null })
  const published = outline.requirements.filter(row => row.delivery && row.delivery.status !== 'pending')
  const count = published.filter(row => row.categories.some(tag => tag.subcategory === 'lector')).length
  outline.client_visibility = {
    reason: null, client_reads_project: published.length > 0, general: published.length,
    levels: [{ category: 'roles', subcategory: 'lector', count }], published: published.map(row => row.id),
  }
  return outline
}
const APPROVED = place('approved', { answer: { decision: 'approved', by: 'Nora Díaz', at: '2026-12-20T15:00:00Z', message: '' } })
const editor = () => wrapper.findComponent(RequirementTestDataEditor)
const openFirst = () => wrapper.get('[data-testid="requirement-toggle"]').trigger('click')

beforeEach(() => {
  jest.resetAllMocks()
  global.useI18n = () => outlineI18n()
  global.useLocalePath = () => path => path
  team = library()
  client = library({ count: 2, general: [], requirements: library().requirements.slice(0, 2) })
  mockPost.mockResolvedValue({ data: {} })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n; delete global.useLocalePath })

// El cliente lee lo que se publica, y quien edita sabe cuánto es y dónde está.
it.each([
  ['without a project', library({ project: null }), 'Nada todavía: la propuesta aún no tiene proyecto.'],
  ['before the first delivery', library(), 'Nada todavía. Lo verá cuando publiques una entrega.'],
  ['with a draft', delivered(place('pending')), 'Nada todavía. Lo verá cuando publiques una entrega.'],
  ['with cases published', delivered(APPROVED, place('in_review')), '2 de 3 casos, publicados en Entregas. Cada cambio en ellos le llega al guardarlo.'],
])('says what the client reads %s', async (_name, reading, text) => {
  team = reading
  await render()
  expect(wrapper.get('[data-testid="requirement-published"]').text()).toBe(text)
})

it('leads to the deliveries of its project', async () => {
  await render()
  expect(wrapper.get('[data-testid="requirement-open-delivery"]').attributes('href')).toBe('/platform/projects/5/delivery')
})

it.each([[place('pending'), 'Está en el borrador de la entrega «Préstamos».'], [place('in_review'), 'Está en la entrega «Préstamos».']])('says in which delivery a case is', async (at, text) => {
  team = delivered(at)
  await render()
  await openFirst()
  expect(wrapper.get('[data-testid="requirement-stage"]').text()).toBe(text)
})

// Lo aprobado se ve cerrado: ni editar, ni retirar, ni cambiar sus datos. Queda la versión nueva.
it('closes what the client approved', async () => {
  team = delivered(APPROVED)
  await render()
  await openFirst()
  expect(wrapper.get('[data-testid="requirement-locked"]').text()).toContain('Lo aprobó Nora Díaz (Dom, 20 dic 2026). No se puede cambiar')
  expect(['requirement-withdraw', 'requirement-edit-case'].filter(id => wrapper.find(`[data-testid="${id}"]`).exists())).toEqual([])
  expect(wrapper.get('[data-testid="requirement-edit-text"]').text()).toBe('Notas del equipo')
})

it('replaces what was approved with a new version', async () => {
  team = delivered(APPROVED)
  await render()
  await openFirst()
  await press('requirement-new-version')
  expect(writer().props()).toMatchObject({ mode: 'version', requirement: team.requirements[0] })
  mockPost.mockResolvedValue({ data: { req_id: 'REQ-001', version: 2 } })
  await writer().props('save')({ request_id: 'r1', code: 'REQ-001' })
  expect(mockPost).toHaveBeenCalledWith(`${BASE}versions/`, { request_id: 'r1', code: 'REQ-001' })
  expect(mockNotify.success).toHaveBeenCalledWith({ title: 'REQ-001 volvió a revisión', detail: 'Es la versión 2. El cliente recibirá un aviso.' })
})

it('only the notes of the team stay open in an approved case', async () => {
  team = delivered(APPROVED)
  await render()
  await openFirst()
  await press('requirement-edit-text')
  expect(writer().props('mode')).toBe('team')
})

it('reads every version of a case', async () => {
  team = delivered(APPROVED)
  await render()
  await openFirst()
  await press('requirement-versions-open')
  const history = wrapper.findComponent(RequirementVersions)
  mockGet.mockResolvedValueOnce({ data: { versions: [] } })
  await history.props('read')('REQ-001')
  expect(mockGet).toHaveBeenLastCalledWith(`${BASE}versions/?code=REQ-001`)
})

// Quien cambia un dato de arriba sabe cuántos casos publicados lo usan.
it.each([
  ['nobody reads them', [], ''], ['one case does', [place('in_review')], 'El cliente los verá al guardar: 1 caso publicado los usa.'],
  ['several do', [APPROVED, place('in_review')], 'El cliente los verá al guardar: 2 casos publicados los usan.'],
])('warns about the data of a group when %s', async (_name, places, text) => {
  team = delivered(...places)
  await render()
  await wrapper.get('button[aria-label="Editar datos de prueba de Lector"]').trigger('click')
  expect(editor().props('live')).toBe(text)
})

it('says that the client already reads a published case', async () => {
  team = delivered(place('in_review'))
  await render()
  await openFirst()
  await press('requirement-edit-text')
  expect(writer().props()).toMatchObject({ live: true, mode: 'case' })
})

it('explains that the proposal belongs to another client', async () => {
  team.client_visibility.reason = 'other_client'
  await render()
  expect(wrapper.find('[data-testid="requirement-share"]').exists()).toBe(false)
  expect(wrapper.get('[data-testid="requirement-client-view"]').attributes('disabled')).toBe('')
  expect(wrapper.get('[data-testid="requirement-published"]').text()).toBe(
    'Esta propuesta es de otro cliente, y el del proyecto no la ve. De los datos de prueba, aquí sólo puedes cambiar los de cada caso. Los generales y los de una categoría visible los verá el cliente actual: cámbialos desde una propuesta suya.')
})

// El servidor no deja cambiar desde aquí lo que lee el cliente del proyecto: tampoco se ofrece.
it('offers to change only the data of each case when the proposal belongs to another client', async () => {
  team.client_visibility.reason = 'other_client'
  await render()
  await openFirst()
  expect(wrapper.find('[data-testid="requirement-edit-level"]').exists()).toBe(false)
  expect(wrapper.find('[data-testid="requirement-add-level"]').exists()).toBe(false)
  expect(wrapper.find('[data-testid="requirement-edit-case"]').exists()).toBe(true)
})

// Lo que dejó el cliente anterior no lo lee ningún cliente: desde cualquier propuesta del proyecto se puede ordenar.
it('lets the team tidy up what was left apart from the proposal of another client', async () => {
  team.client_visibility.reason = 'other_client'
  team.dimensions.push(leftApart(datum('a1', 'Cuenta', 'La de antes')))
  await render()
  expect(wrapper.get('[data-testid="requirement-published"]').text()).toContain('aquí sólo puedes cambiar los de cada caso y los de «Cliente anterior».')
  await wrapper.get('[data-testid="requirement-group-by"]').setValue('cliente-anterior-1')
  expect(wrapper.findAll('[data-testid="requirement-edit-level"]').map(button => button.attributes('aria-label'))).toEqual(['Editar datos de prueba de Roles: Lector'])
  await press('requirement-edit-level')
  expect(editor().props()).toMatchObject({ target: { category: 'cliente-anterior-1', subcategory: 'nivel-1' }, live: '' })
})

// Ahí no se empieza nada nuevo: ni un caso, que el servidor rechaza, ni un dato.
it('starts nothing new in what was left apart', async () => {
  team.dimensions.push(leftApart(datum('a1', 'Cuenta', 'La de antes')))
  await render()
  await wrapper.get('[data-testid="requirement-group-by"]').setValue('cliente-anterior-1')
  expect(wrapper.find('[data-testid="requirement-new-in-node"]').exists()).toBe(false)
  expect(wrapper.find('[data-testid="requirement-add-level"]').exists()).toBe(false)
})

// Con otra fase a la vista, el cliente ya puede leer lo general y lo de cada categoría: se dice aquí y al editarlos.
it('warns that the client already reads the data of the project', async () => {
  team.client_visibility = {
    ...team.client_visibility, client_reads_project: true, general: 1,
    levels: [{ category: 'roles', subcategory: 'lector', count: 1 }],
  }
  await render()
  expect(wrapper.get('[data-testid="requirement-published"]').text()).toBe(
    'Este levantamiento sólo lo ve el equipo. Los datos generales y los de una categoría son del proyecto: el cliente ya puede verlos, porque se le muestra otra fase.')
  await wrapper.get('button[aria-label="Editar datos de prueba de Lector"]').trigger('click')
  expect(editor().props('live')).toBe('El cliente los verá al guardar: 1 caso publicado los usa.')
})

// Los datos de un caso siguen a su propuesta: si no se muestra, el editor no avisa de más.
it('keeps the data of a private requirement private', async () => {
  team.client_visibility = { ...team.client_visibility, client_reads_project: true, general: 1 }
  await render()
  await openFirst()
  await press('requirement-edit-case')
  expect(editor().props('live')).toBe('')
})

// Lo de una categoría interna nunca le llega al cliente: ahí tampoco se avisa.
it('does not warn about an internal category', async () => {
  team = delivered(place('in_review'))
  await render()
  await wrapper.get('[data-testid="requirement-group-by"]').setValue('modulos')
  await wrapper.get('button[aria-label="Agregar datos de prueba a Catálogo"]').trigger('click')
  expect(editor().props('live')).toBe('')
})

// La vista del cliente es otra lectura del servidor y no ofrece editar.
it('reads as the client before publishing', async () => {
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
    target: { category: 'roles', subcategory: 'lector' }, name: 'Lector', etag: 'v1', live: '',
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
  team = delivered(place('in_review'))
  await render()
  await openFirst()
  answers({ status: 409, data: { code: 'cases_confirmation_required', preview_hash: 'h1', preview: { withdrawn: [{ req_id: 'REQ-001', test_data: 2 }] } } })
  await press('requirement-withdraw')
  const modal = wrapper.findComponent({ name: 'ConfirmModal' })
  expect(modal.props('message')).toBe('«Buscar un libro» sale del levantamiento, con sus 2 datos de prueba. El cliente deja de verlo entre lo que tiene que probar. No se puede deshacer.')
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

// La firma no cierra los casos: sólo los textos que no lo son. Se dice, y se llega a la copia de lo firmado.
it('keeps the cases of a signed discovery open', async () => {
  team = library({ text_locked: true })
  await render()
  await openFirst()
  expect(wrapper.get('[data-testid="requirement-signed"]').text()).toContain('Los casos que el cliente no ha aprobado se pueden corregir.')
  expect(['requirement-new-case', 'requirement-new-in-node', 'requirement-edit-text', 'requirement-edit-case'].map(id => wrapper.find(`[data-testid="${id}"]`).exists())).toEqual([true, true, true, true])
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
