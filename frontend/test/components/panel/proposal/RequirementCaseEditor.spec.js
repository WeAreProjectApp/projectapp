import { flushPromises, mount } from '@vue/test-utils'
import RequirementCaseEditor from '~/components/panel/proposal/RequirementCaseEditor.vue'
import { datum, requirement } from '../../../helpers/requirementOutline'

let wrapper
const existing = () => requirement('REQ-002', 'Reservar un libro', {
  roles: [{ name: 'Lector', actions: 'Reservar', visibility: 'Su lugar' }], internal_notes: 'Acta del 12',
  workflows: [{ trigger: 'Pulsa «Reservar».', note: '', steps: ['Se comprueba el préstamo.', 'Se guarda su lugar.'] }],
})
function render(props = {}) {
  wrapper = mount(RequirementCaseEditor, {
    props: { requirement: existing(), save: jest.fn().mockResolvedValue({ added: [] }), reload: jest.fn(), ...props }, attachTo: document.body, global: { stubs: { teleport: true } },
  })
}
const byId = testId => wrapper.get(`[data-testid="${testId}"]`)
const steps = () => wrapper.findAll('[data-testid="requirement-case-step"] textarea')
const submit = async () => { await wrapper.get('form').trigger('submit'); await flushPromises() }
const cancel = () => wrapper.findAll('button').find(button => button.text() === 'Cancelar')
const change = (call = 0) => wrapper.props('save').mock.calls[call][0].changes[0]
const conflict = { response: { status: 409, data: { code: 'stale_case', detail: 'Otra persona cambió REQ-002.' } } }

afterEach(() => wrapper.unmount())

// Sólo viaja lo que esta persona cambió, con la huella de lo que leyó.
it('sends only the changed fields', async () => {
  render()
  await byId('requirement-case-description').setValue('El lector guarda su lugar en la fila.')
  await submit()
  expect(change()).toEqual({ mode: 'update', code: 'REQ-002', if_match: 'e-REQ-002', description: 'El lector guarda su lugar en la fila.' })
  expect(wrapper.emitted('saved')).toEqual([[{ added: [] }]])
})

// Un caso nuevo lleva su lugar y su clasificación; las filas vacías no viajan.
it('creates a requirement where it was asked for', async () => {
  const place = { after: 'REQ-002', categories: [{ category: 'roles', subcategory: 'lector' }] }
  render({ requirement: null, place, placeName: 'Lector' })
  await byId('requirement-case-title').setValue('Renovar un préstamo')
  await byId('requirement-case-trigger').setValue('Faltan dos días.')
  await steps()[0].setValue('Se avisa al lector.')
  await byId('requirement-case-add-step').trigger('click')
  await submit()
  expect(change()).toMatchObject({ mode: 'add', ...place, title: 'Renovar un préstamo', roles: [], workflows: [{ trigger: 'Faltan dos días.', note: '', steps: ['Se avisa al lector.'] }] })
  expect(change()).not.toHaveProperty('code')
})

// Enter en una casilla de un renglón enviaría el caso a medio escribir. En un texto largo sigue bajando de renglón.
it.each([['requirement-case-title', true], ['requirement-case-module', true], ['requirement-case-description', false]])('%s stops Enter: %s', (field, stopped) => {
  render()
  const enter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
  byId(field).element.dispatchEvent(enter)
  expect(enter.defaultPrevented).toBe(stopped)
})

// El módulo vacío toma el del título que tiene encima, y quien escribe lo sabe antes de guardar.
it.each([
  ['where it is', {}, 'Si lo dejas vacío: MÓDULO 1 · Catálogo, por el lugar donde está.'],
  ['where a new one goes', { requirement: null }, 'Si lo dejas vacío: MÓDULO 1 · Catálogo, por el lugar donde queda.'],
])('says which module an empty field takes, %s', (_name, props, hint) => {
  render({ modulePlace: 'MÓDULO 1 · Catálogo', ...props })
  expect(wrapper.text()).toContain(hint)
})

// Quien agrega un paso sigue escribiendo sin buscar la casilla.
it('takes the focus to the step that was added', async () => {
  render()
  await byId('requirement-case-add-step').trigger('click')
  await flushPromises()
  expect(document.activeElement).toBe(steps().at(-1).element)
  expect(steps()).toHaveLength(3)
})

// Lo que falta puede quedar arriba, fuera de la vista: sin ir hasta allí, el botón parece no hacer nada.
it.each([
  ['the note of another version', { mode: 'version', requirement: { ...existing(), test_data: [] } }, 'requirement-version-note', 'Escribe por qué cambia.'],
  ['the title of a new requirement', { requirement: null }, 'requirement-case-title', 'Completa título.'],
])('takes whoever saves to %s', async (_name, props, field, said) => {
  render(props)
  await byId('requirement-case-save').trigger('click')
  await flushPromises()
  expect(document.activeElement).toBe(byId(field).element)
  expect(wrapper.text()).toContain(said)
  expect(wrapper.props('save')).not.toHaveBeenCalled()
})

it('reorders the steps', async () => {
  render()
  await wrapper.get('button[aria-label="Subir el paso 2"]').trigger('click')
  await submit()
  expect(change().workflows[0].steps).toEqual(['Se guarda su lugar.', 'Se comprueba el préstamo.'])
})

it('removes a step', async () => {
  render()
  await wrapper.get('button[aria-label="Quitar el paso 1"]').trigger('click')
  expect(steps().map(field => field.element.value)).toEqual(['Se guarda su lugar.'])
})

// Si otra persona cambió el caso, se dice qué cambió y el borrador sigue ahí.
it('keeps the draft after a conflict', async () => {
  const save = jest.fn().mockRejectedValueOnce(conflict).mockResolvedValue({ added: [] })
  render({ save, reload: jest.fn().mockResolvedValue({ ...existing(), expected_result: 'Recibe un aviso.', etag: 'e2' }) })
  await byId('requirement-case-title').setValue('Reservar un libro prestado')
  await submit()
  expect(byId('requirement-case-conflict').text()).toContain('Cambió el resultado esperado.')
  expect(document.activeElement).toBe(byId('requirement-case-conflict').element)
  await byId('requirement-case-overwrite').trigger('click')
  await flushPromises()
  expect(change(1)).toEqual({ mode: 'update', code: 'REQ-002', if_match: 'e2', title: 'Reservar un libro prestado' })
})

it('takes what the server has now', async () => {
  render({ save: jest.fn().mockRejectedValue(conflict), reload: jest.fn().mockResolvedValue({ ...existing(), title: 'Pedir un libro', etag: 'e2' }) })
  await byId('requirement-case-title').setValue('Otro título')
  await submit()
  await byId('requirement-case-take-current').trigger('click')
  expect(byId('requirement-case-title').element.value).toBe('Pedir un libro')
  expect(wrapper.find('[data-testid="requirement-case-conflict"]').exists()).toBe(false)
})

// Si tampoco se puede leer cómo quedó, el mensaje dice qué pasó y el borrador sigue.
it('tells the conflict when the current case cannot be read', async () => {
  render({ save: jest.fn().mockRejectedValue(conflict), reload: jest.fn().mockRejectedValue(new Error('sin red')) })
  await byId('requirement-case-title').setValue('Otro título')
  await submit()
  expect(wrapper.get('[role="alert"]').text()).toBe('Otra persona cambió REQ-002.')
  expect(byId('requirement-case-title').element.value).toBe('Otro título')
})

// El error del servidor se lee arriba y recibe el foco.
it('brings the focus to the error', async () => {
  render({ save: jest.fn().mockRejectedValue({ response: { status: 400, data: { detail: 'REQ-002: el documento leería como otra cosa la línea «Rol de quien busca».' } } }) })
  await byId('requirement-case-description').setValue('Rol de quien busca')
  await submit()
  expect(document.activeElement.textContent).toContain('leería como otra cosa')
  expect(wrapper.emitted('saved')).toBeUndefined()
})

// Cerrar con cambios pregunta; sin ellos, cierra.
it('asks before losing changes', async () => {
  render()
  await byId('requirement-case-title').setValue('Otro')
  await cancel().trigger('click')
  expect(wrapper.emitted('close')).toBeUndefined()
  await byId('requirement-discard').trigger('click')
  expect(wrapper.emitted('close')).toHaveLength(1)
})

// La pregunta sale justo encima de los botones y con el foco. Quien se queda vuelve a donde estaba.
it('asks beside the button that was pressed', async () => {
  render()
  await byId('requirement-case-title').setValue('Otro')
  await cancel().trigger('click')
  expect(document.activeElement).toBe(byId('requirement-unsaved').element)
  expect(byId('requirement-unsaved').element.parentElement.nextElementSibling).toBe(byId('base-modal-actions').element)
  await byId('requirement-stay').trigger('click')
  await flushPromises()
  expect(document.activeElement).toBe(cancel().element)
})

it('retries the same write with the same identifier', async () => {
  const save = jest.fn().mockRejectedValueOnce(new Error('sin red')).mockResolvedValue({ added: [] })
  render({ save })
  await byId('requirement-case-title').setValue('Reservar')
  await submit()
  await submit()
  expect(save.mock.calls[0][0].request_id).toBe(save.mock.calls[1][0].request_id)
})

// ── Un caso aprobado: sólo una versión nueva cambia lo que dice ──

const askedFirst = () => jest.fn().mockRejectedValueOnce({ response: { status: 409, data: {
  code: 'cases_confirmation_required', detail: 'REQ-002 vuelve a «En revisión».', preview_hash: 'h1', preview: {} } } }).mockResolvedValue({ version: 2 })

// Lleva su nota y sólo lo que cambió. Primero se ve qué va a pasar, y después se crea.
it('creates a new version in two steps', async () => {
  const save = askedFirst()
  render({ mode: 'version', save })
  await byId('requirement-version-note').setValue('La biblioteca bajó el plazo.')
  await byId('requirement-case-expected').setValue('Dura dos días.')
  await submit()
  expect(byId('requirement-reach').text()).toContain('REQ-002 vuelve a «En revisión».')
  expect(wrapper.emitted('saved')).toBeUndefined()
  await byId('requirement-reach-confirm').trigger('click')
  await flushPromises()
  const version = { code: 'REQ-002', if_match: 'e-REQ-002', change_note: 'La biblioteca bajó el plazo.', content: { expected_result: 'Dura dos días.' } }
  expect(save.mock.calls.map(([payload]) => payload)).toEqual([
    { request_id: expect.any(String), ...version }, { request_id: expect.any(String), ...version, confirm: true, preview_hash: 'h1' }])
  expect(wrapper.emitted('saved')).toEqual([[{ version: 2 }]])
})

// Los datos de la versión aprobada se quedan con ella; la nueva puede cambiar sólo los suyos.
it('a new version may change only its data', async () => {
  render({ mode: 'version', requirement: requirement('REQ-002', 'Reservar un libro', { test_data: [datum('d1', 'Libro', 'LIB-0101')] }) })
  await byId('requirement-version-note').setValue('Ese libro ya no está.')
  await byId('requirement-version-data').get('textarea').setValue('LIB-0999')
  await submit()
  expect(wrapper.props('save').mock.calls[0][0]).toMatchObject({
    content: {}, test_data: [{ mode: 'replace', entries: [{ id: 'd1', group: 1, label: 'Libro', value: 'LIB-0999' }] }] })
})

it('asks before losing the note of a new version', async () => {
  render({ mode: 'version' })
  await byId('requirement-version-note').setValue('La biblioteca bajó el plazo.')
  await cancel().trigger('click')
  expect(byId('requirement-unsaved').exists()).toBe(true)
  expect(wrapper.emitted('close')).toBeUndefined()
})

it('opens only the notes of the team in an approved case', async () => {
  render({ mode: 'team' })
  expect(wrapper.find('[data-testid="requirement-case-title"]').exists()).toBe(false)
  await byId('requirement-case-notes').setValue('Acta del 20')
  await submit()
  expect(change()).toEqual({ mode: 'update', code: 'REQ-002', if_match: 'e-REQ-002', internal_notes: 'Acta del 20' })
})
