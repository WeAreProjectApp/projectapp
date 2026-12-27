import { flushPromises, mount } from '@vue/test-utils'
import RequirementDocumentReplace from '~/components/panel/proposal/RequirementDocumentReplace.vue'

const NOTHING = { added: [], returned: [], changed: [], withdrawn: [], moved: [], texts: false, signed: false }
const report = (changes = {}) => ({ valid: true, diagnostics: [], changes: { ...NOTHING, ...changes } })
const row = (id, title, extra = {}) => ({ req_id: id, title, ...extra })
let wrapper, api
function render(props = {}) {
  api = { validate: jest.fn().mockResolvedValue(report()), saveDocument: jest.fn().mockResolvedValue({ notices: [] }) }
  wrapper = mount(RequirementDocumentReplace, { props: { api, current: { revision: 'r1' }, categoriesEtag: 'c1', ...props }, attachTo: document.body, global: { stubs: { teleport: true } } })
}
const find = id => wrapper.find(`[data-testid="requirement-document-${id}"]`)
const send = async () => { await wrapper.get('form').trigger('submit'); await flushPromises() }
async function review(changes) {
  if (changes) api.validate.mockResolvedValue(report(changes))
  await find('text').setValue('### REQ-001 — Buscar')
  await send()
}
afterEach(() => wrapper.unmount())

// Primero se ve qué entra, qué cambia y qué se retira. Hasta ahí no se guarda nada.
it('says what the document would do before saving it', async () => {
  render()
  await review({ added: [row('REQ-004', 'Renovar')], changed: [row('REQ-002', 'Reservar', { parts: ['workflows', 'test_data'] })], withdrawn: [row('REQ-003', 'Devolver')], texts: true })
  expect(find('changes').findAll('h3').map(title => title.text())).toEqual(['Entran · 1', 'Cambian · 1', 'Se retiran · 1'])
  expect(find('changes').findAll('li').map(item => item.text().replace(/\s+/g, ' '))).toEqual([
    'REQ-004 · Renovar', 'REQ-002 · Reservar: los pasos, sus datos de prueba', 'REQ-003 · Devolver'])
  expect(find('changes').text()).toContain('los textos que no son casos')
  expect(api.saveDocument).not.toHaveBeenCalled()
})

// Uno que vuelve no es nuevo: el cliente ya lo había visto, y lo lee otra vez al guardar.
it('tells a case that comes back from a new one, with its state', async () => {
  render()
  await review({ added: [row('REQ-004', 'Renovar')], returned: [row('REQ-003', 'Devolver', { parts: ['workflows'], status: 'objected' })] })
  expect(find('changes').findAll('h3').map(title => title.text())).toEqual(['Entran · 1', 'Vuelven · 1'])
  expect(find('changes').findAll('li')[1].text().replace(/\s+/g, ' ')).toBe('REQ-003 · Devolver: los pasosCon observaciones')
})

it('saves over the text that was on the page', async () => {
  render()
  await review({ added: [row('REQ-004', 'Renovar')] })
  await send()
  expect(api.saveDocument).toHaveBeenCalledWith({ schema_version: 1, markdown: '### REQ-001 — Buscar', revision: 'r1', categories_etag: 'c1' }, true)
  expect(wrapper.emitted('saved')).toEqual([[{ notices: [] }]])
})

it('creates the first discovery without a revision', async () => {
  render({ current: null, categoriesEtag: '' })
  await review({ added: [row('REQ-001', 'Buscar')] })
  await send()
  expect(api.saveDocument).toHaveBeenCalledWith({ schema_version: 1, markdown: '### REQ-001 — Buscar' }, false)
})

// Con un aprobado de por medio no se puede guardar, y se dice cuál y qué hacer.
it('stops at what the client approved', async () => {
  render()
  await review({ changed: [row('REQ-002', 'Reservar', { parts: ['title'], approved: true })], withdrawn: [row('REQ-005', 'Multas', { approved: true })] })
  expect(find('changes').text()).toContain('El cliente ya aprobó REQ-002, REQ-005. Déjalos como estaban en el documento, o crea una versión nueva de cada uno en «Por categorías».')
  expect(find('save').exists()).toBe(false)
})

it('speaks of one when only one is approved', async () => {
  render()
  await review({ changed: [row('REQ-002', 'Reservar', { parts: ['title'], approved: true })] })
  expect(find('changes').text()).toContain('El cliente ya aprobó REQ-002. Déjalo como estaba en el documento, o crea una versión nueva en «Por categorías».')
})

it('has nothing to save when the document says the same', async () => {
  render()
  await review()
  expect(find('changes').text()).toContain('dice lo mismo que ya está guardado')
  expect(find('save').exists()).toBe(false)
})

it('names the rows that have to be corrected', async () => {
  render()
  api.validate.mockResolvedValue({ valid: false, diagnostics: [{ line: 7, message: 'El identificador está repetido.' }] })
  await review()
  expect(find('problems').findAll('li').map(item => item.text())).toEqual(['Renglón 7: El identificador está repetido.'])
  expect(document.activeElement).toBe(find('problems').element)
  expect(find('text').element.value).toBe('### REQ-001 — Buscar')
})

// Lo que el cliente ya ve se confirma aparte, con lo que diga el servidor.
it('confirms what reaches the client', async () => {
  render()
  await review({ changed: [row('REQ-002', 'Reservar', { parts: ['title'] })] })
  api.saveDocument.mockRejectedValueOnce({ response: { status: 409, data: { code: 'cases_confirmation_required', detail: 'El cliente verá lo nuevo en REQ-002.', preview_hash: 'h1', preview: {} } } })
  await send()
  expect(wrapper.get('[data-testid="requirement-reach"]').text()).toContain('El cliente verá lo nuevo en REQ-002.')
  // Sólo reemplaza el botón del aviso: otro igual más abajo preguntaría otra vez, y parecería que no hace nada.
  expect(wrapper.findAll('button').filter(button => button.text() === 'Reemplazar')).toHaveLength(1)
  await wrapper.get('[data-testid="requirement-reach-confirm"]').trigger('click')
  await flushPromises()
  expect(api.saveDocument.mock.calls[1][0]).toMatchObject({ revision: 'r1', confirm: true, preview_hash: 'h1' })
  expect(wrapper.emitted('saved')).toHaveLength(1)
})

it('keeps the document when it could not be saved', async () => {
  render()
  await review({ added: [row('REQ-004', 'Renovar')] })
  api.saveDocument.mockRejectedValueOnce({ response: { status: 409, data: { detail: 'El levantamiento cambió.' } } })
  await send()
  expect(wrapper.get('[role="alert"]').text()).toBe('El levantamiento cambió.')
  expect(find('text').element.value).toBe('### REQ-001 — Buscar')
})

it('going back to the document leaves the question behind', async () => {
  render()
  await review({ changed: [row('REQ-002', 'Reservar', { parts: ['title'] })] })
  api.saveDocument.mockRejectedValueOnce({ response: { status: 409, data: { code: 'cases_confirmation_required', detail: 'El cliente verá lo nuevo en REQ-002.', preview_hash: 'h1', preview: {} } } })
  await send()
  await wrapper.findAll('button').find(button => button.text() === 'Volver al documento').trigger('click')
  expect(wrapper.find('[data-testid="requirement-reach"]').exists()).toBe(false)
  expect(find('text').element.value).toBe('### REQ-001 — Buscar')
})
