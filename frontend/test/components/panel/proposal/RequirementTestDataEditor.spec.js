import { flushPromises, mount } from '@vue/test-utils'
import RequirementTestDataEditor from '~/components/panel/proposal/RequirementTestDataEditor.vue'
import { datum } from '../../../helpers/requirementOutline'

const save = jest.fn()
const reload = jest.fn()
const ENTRIES = [datum('a', 'Cuenta', 'Ana', { has_password: true }), datum('b', 'Dónde', 'Sala'), datum('c', 'Cuenta', 'Leo', { group: 2 })]
const stale = { response: { status: 409, data: { code: 'stale_test_data', detail: 'Los datos cambiaron.' } } }
const previousUuid = Object.getOwnPropertyDescriptor(global.crypto, 'randomUUID')
let wrapper
let ids

function render(props = {}) {
  wrapper = mount(RequirementTestDataEditor, {
    props: { target: { category: 'roles', subcategory: 'lector' }, name: 'Lector', entries: ENTRIES, etag: 'v1', save, reload, ...props },
    attachTo: document.body, global: { stubs: { BaseModal: { template: '<div><slot /></div>', emits: ['update:modelValue'], name: 'BaseModal' } } },
  })
}
const press = async (text) => {
  await wrapper.findAll('button').find(button => button.text() === text).trigger('click')
  await flushPromises()
}
const send = async () => { await wrapper.get('form').trigger('submit'); await flushPromises() }
const rows = () => wrapper.findAll('[data-testid="requirement-data-row"]')
const sent = () => save.mock.calls.at(-1)[0].changes[0]

beforeEach(() => {
  jest.resetAllMocks()
  ids = 0
  Object.defineProperty(global.crypto, 'randomUUID', { configurable: true, value: () => `intento-${++ids}` })
  save.mockResolvedValue()
})
afterEach(() => {
  wrapper.unmount()
  if (previousUuid) Object.defineProperty(global.crypto, 'randomUUID', previousUuid)
  else delete global.crypto.randomUUID
})

// Enter en el nombre guardaría un dato sin su valor.
it('does not send with Enter', () => {
  render()
  const enter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
  rows()[0].get('input').element.dispatchEvent(enter)
  expect(enter.defaultPrevented).toBe(true)
})

// Guardar manda el nivel entero, en orden y con sus grupos, sin inventar contraseñas.
it('sends the whole level with its groups', async () => {
  render()
  await wrapper.get('input').setValue('Usuario')
  await send()
  expect(save).toHaveBeenCalledWith({ if_match: 'v1', request_id: 'intento-1', changes: [{
    category: 'roles', subcategory: 'lector', mode: 'replace', entries: [
      { id: 'a', group: 1, label: 'Usuario', value: 'Ana' }, { id: 'b', group: 1, label: 'Dónde', value: 'Sala' },
      { id: 'c', group: 2, label: 'Cuenta', value: 'Leo' }],
  }] })
  expect(wrapper.emitted('saved')).toHaveLength(1)
})

it('adds a datum after the others', async () => {
  render()
  await wrapper.get('[data-testid="requirement-data-add"]').trigger('click')
  await rows()[3].get('textarea').setValue('LIB-01')
  await send()
  expect(sent().entries[3]).toEqual({ group: 2, label: '', value: 'LIB-01' })
})

it('reorders data by their buttons', async () => {
  render()
  await wrapper.get('button[aria-label="Bajar el dato 1"]').trigger('click')
  await send()
  expect(sent().entries.map(entry => entry.id)).toEqual(['b', 'a', 'c'])
})

it('removes a datum from the draft', async () => {
  render()
  await wrapper.get('button[aria-label="Quitar el dato 2"]').trigger('click')
  await send()
  expect(sent().entries.map(entry => entry.id)).toEqual(['a', 'c'])
})

// La contraseña que ya existe no se ve: se deja, se cambia o se quita.
it.each([
  ['Cambiar contraseña', async () => rows()[0].get('input[type="password"]').setValue('Nueva-1'), { password: 'Nueva-1' }],
  ['Cambiar contraseña', async () => {}, {}],
  ['Quitar contraseña', async () => {}, { password: '' }],
])('handles «%s»', async (action, then, expected) => {
  render()
  await press(action)
  await then()
  await send()
  expect(sent().entries[0]).toEqual({ id: 'a', group: 1, label: 'Cuenta', value: 'Ana', ...expected })
})

it('leaves the password as it was', async () => {
  render()
  await press('Quitar contraseña')
  await press('Dejar la contraseña como estaba')
  await send()
  expect(sent().entries[0]).toEqual({ id: 'a', group: 1, label: 'Cuenta', value: 'Ana' })
})

// Si otra persona guardó antes, el borrador sigue y se ve lo que hay ahora.
it('keeps the draft beside the new state', async () => {
  save.mockRejectedValueOnce(stale)
  reload.mockResolvedValue({ entries: [datum('z', 'Cuenta', 'Nora')], etag: 'v2' })
  render()
  await wrapper.get('input').setValue('Usuario')
  await send()
  expect(wrapper.get('[data-testid="requirement-data-conflict"]').text()).toContain('Nora')
  expect(wrapper.get('input').element.value).toBe('Usuario')
  expect(wrapper.emitted('saved')).toBeUndefined()
})

// Guardar el borrador usa la huella nueva, y lo que ya no existe vuelve como dato nuevo.
it('saves the draft over the new state', async () => {
  save.mockRejectedValueOnce(stale)
  reload.mockResolvedValue({ entries: [ENTRIES[0]], etag: 'v2' })
  render()
  await send()
  await wrapper.get('[data-testid="requirement-data-overwrite"]').trigger('click')
  await flushPromises()
  expect(save.mock.calls[1][0].if_match).toBe('v2')
  expect(sent().entries.map(entry => entry.id)).toEqual(['a', undefined, undefined])
})

it('takes the new state instead of the draft', async () => {
  save.mockRejectedValueOnce(stale)
  reload.mockResolvedValue({ entries: [datum('z', 'Cuenta', 'Nora')], etag: 'v2' })
  render()
  await send()
  await wrapper.get('[data-testid="requirement-data-take-current"]').trigger('click')
  expect(rows()).toHaveLength(1)
  expect(rows()[0].get('textarea').element.value).toBe('Nora')
})

// Desde ahí se sigue como si se acabara de abrir: sin aviso, con la huella nueva y sin nada por guardar.
it('continues from the state that was taken', async () => {
  save.mockRejectedValueOnce(stale)
  reload.mockResolvedValue({ entries: [datum('z', 'Cuenta', 'Nora')], etag: 'v2' })
  render()
  await send()
  await wrapper.get('[data-testid="requirement-data-take-current"]').trigger('click')
  expect(wrapper.find('[data-testid="requirement-data-conflict"]').exists()).toBe(false)
  await send()
  expect(save.mock.calls[1][0].if_match).toBe('v2')
  expect(sent().entries.map(entry => entry.id)).toEqual(['z'])
})

it('has nothing to discard after taking the new state', async () => {
  save.mockRejectedValueOnce(stale)
  reload.mockResolvedValue({ entries: [datum('z', 'Cuenta', 'Nora')], etag: 'v2' })
  render()
  await wrapper.get('input').setValue('Usuario')
  await send()
  await wrapper.get('[data-testid="requirement-data-take-current"]').trigger('click')
  await press('Cancelar')
  expect(wrapper.emitted('close')).toHaveLength(1)
})

// La ayuda sale sólo cuando el valor perdería sus asteriscos.
it('explains how to keep the asterisks of a value', async () => {
  render()
  const help = 'entre comillas invertidas'
  const before = wrapper.text()
  await wrapper.get('textarea').setValue('Clave*2026*x')
  expect(before).not.toContain(help)
  expect(wrapper.text()).toContain(help)
})

// Reintentar tras perder la respuesta no cuenta como otra escritura.
it('repeats the same attempt after a lost answer', async () => {
  save.mockRejectedValueOnce(new Error('sin red'))
  render()
  await send()
  expect(wrapper.get('[role="alert"]').text()).toBe('No se pudieron guardar los datos. Vuelve a intentarlo.')
  await send()
  expect(save.mock.calls.map(([payload]) => payload.request_id)).toEqual(['intento-1', 'intento-1'])
})

it('asks before losing a draft', async () => {
  render()
  await wrapper.get('input').setValue('Usuario')
  await press('Cancelar')
  expect(wrapper.emitted('close')).toBeUndefined()
  expect(document.activeElement).toBe(wrapper.get('[data-testid="requirement-unsaved"]').element)
  await press('Descartar')
  expect(wrapper.emitted('close')).toHaveLength(1)
})

it('closes at once without changes', async () => {
  render()
  await press('Cancelar')
  expect(wrapper.emitted('close')).toHaveLength(1)
})

it('explains the reach of the change', () => {
  render({ live: 'El cliente los verá al guardar: 2 casos publicados los usan.', sharedCatalog: true })
  expect(wrapper.get('[data-testid="requirement-data-live"]').text()).toBe('El cliente los verá al guardar: 2 casos publicados los usan.')
  expect(wrapper.text()).toContain('Este nivel lo comparten todas las fases del proyecto.')
})

// Quitar un dato que otros casos usan se pregunta con sus códigos, y se confirma justo eso.
it('asks before removing a datum that is in use', async () => {
  const save = jest.fn().mockRejectedValueOnce({ response: { status: 409, data: { code: 'cases_confirmation_required', preview_hash: 'h1',
    detail: 'Hay casos que usan un dato que se va a quitar. Revísalo y confirma.', preview: { removed: [{ id: 'r1', label: 'Cuenta', used_by: ['REQ-002', 'REQ-005'] }] } } } }).mockResolvedValue({})
  render({ save })
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('[data-testid="requirement-reach"]').text()).toContain('Cuenta · REQ-002, REQ-005')
  expect(wrapper.get('[data-testid="requirement-reach-confirm"]').text()).toBe('Quitar de todas formas')
  await wrapper.get('[data-testid="requirement-reach-confirm"]').trigger('click')
  await flushPromises()
  expect(save.mock.calls[1][0]).toMatchObject({ confirm: true, preview_hash: 'h1' })
  expect(save.mock.calls[1][0].request_id).not.toBe(save.mock.calls[0][0].request_id)
  expect(wrapper.emitted('saved')).toHaveLength(1)
})

// Lo de un cliente anterior se borra para siempre: el botón dice que se quita, no que se guarda.
it('asks before taking away what a previous client left', async () => {
  const detail = 'Se borran 2 datos de un cliente anterior, 1 con contraseña. No se puede deshacer. Revísalo y confirma.'
  save.mockRejectedValueOnce({ response: { status: 409, data: { code: 'cases_confirmation_required', detail, preview_hash: 'h1',
    preview: { apart_removed: [{ id: 'r1', label: 'Cuenta', has_password: true }, { id: 'r2', label: 'Dónde', has_password: false }] } } } })
  render({ save })
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('[data-testid="requirement-reach"]').text()).toContain(detail)
  expect(wrapper.get('[data-testid="requirement-reach-confirm"]').text()).toBe('Quitar de todas formas')
})

// Si el cliente ya ve ese caso, se dice antes de guardar. Seguir editando no guarda nada.
it('says what the client is about to read before saving', async () => {
  const detail = 'Este cambio llega a la entrega «Préstamos». El cliente verá lo nuevo en REQ-002, en revisión. Revísalo y confirma.'
  save.mockRejectedValueOnce({ response: { status: 409, data: { code: 'cases_confirmation_required', detail, preview_hash: 'h1', preview: { delivery: [] } } } })
  render({ target: { req_id: 'REQ-002' } })
  await send()
  const reach = wrapper.get('[data-testid="requirement-reach"]')
  expect(reach.text()).toContain(detail)
  expect(document.activeElement).toBe(reach.element)
  await wrapper.get('[data-testid="requirement-reach-stay"]').trigger('click')
  await flushPromises()
  expect(wrapper.find('[data-testid="requirement-reach"]').exists()).toBe(false)
  expect(save).toHaveBeenCalledTimes(1)
  expect(wrapper.emitted('saved')).toBeUndefined()
})

it('stops at the limit of a level', () => {
  render({ entries: Array.from({ length: 40 }, (_item, index) => datum(`d${index}`, `Libro ${index}`, 'x')) })
  expect(wrapper.get('[data-testid="requirement-data-add"]').attributes('disabled')).toBe('')
})
