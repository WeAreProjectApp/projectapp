import { flushPromises, mount } from '@vue/test-utils'
import RequirementUsedDataEditor from '~/components/panel/proposal/RequirementUsedDataEditor.vue'
import { datum, leftApart, library, used } from '../../../helpers/requirementOutline'

let wrapper
function render(outline = library(), uses = [], save = jest.fn().mockResolvedValue({}), reload = jest.fn()) {
  wrapper = mount(RequirementUsedDataEditor, { props: { requirement: { ...outline.requirements[1], uses }, outline, save, reload }, attachTo: document.body, global: { stubs: { teleport: true } } })
}
const box = id => wrapper.get(`[data-testid="requirement-used-${id}"] input, input[data-testid="requirement-used-${id}"]`)
const submit = async () => { await wrapper.get('form').trigger('submit'); await flushPromises() }

afterEach(() => wrapper.unmount())

// Se eligen los datos que el cliente puede ver, por nivel, y se guarda la lista entera.
it('saves the whole list of what the requirement uses', async () => {
  render(library(), [used(datum('g1', 'Dirección', 'https://biblioteca.example.test'))])
  expect(wrapper.findAll('[data-testid="requirement-used-level"] legend').map(title => title.text())).toEqual(['Datos generales', 'Roles › Lector'])
  await box('r1').setValue(true)
  await submit()
  expect(wrapper.props('save')).toHaveBeenCalledWith(expect.objectContaining({ if_match: 'v1', changes: [{ req_id: 'REQ-002', mode: 'point', ids: ['g1', 'r1'] }] }))
  expect(wrapper.emitted('saved')).toHaveLength(1)
})

it('leaves internal categories out', () => {
  const outline = library()
  outline.dimensions[1].subcategories[0].test_data = [datum('i1', 'Nota interna', 'Sólo para el equipo')]
  render(outline)
  expect(wrapper.findAll('[data-testid="requirement-used-level"] legend').map(title => title.text())).toEqual(['Datos generales', 'Roles › Lector'])
  expect(wrapper.text()).not.toContain('Sólo para el equipo')
})

// Lo que quedó aparte y el caso todavía usa se ve aquí, dice que el cliente no lo ve y se puede quitar.
it('takes away a datum that the client does not see', async () => {
  const outline = library()
  outline.dimensions.push(leftApart(datum('a1', 'Cuenta', 'La de antes'), datum('a2', 'Sala', 'Norte')))
  render(outline, [used(datum('a1', 'Cuenta', 'La de antes'), 'cliente-anterior-1', 'nivel-1', 'Roles: Lector')])
  const level = wrapper.findAll('[data-testid="requirement-used-level"]').at(-1)
  expect(level.get('[data-testid="requirement-used-hidden"]').text()).toBe('El cliente no lo ve')
  expect(wrapper.text()).not.toContain('Norte')
  await box('a1').setValue(false)
  await submit()
  expect(wrapper.props('save')).toHaveBeenCalledWith(expect.objectContaining({ changes: [{ req_id: 'REQ-002', mode: 'point', ids: [] }] }))
})

// Entre muchos datos se busca, y lo ya elegido no se pierde de vista.
it('finds a datum among many', async () => {
  const outline = library()
  outline.dimensions[0].subcategories[0].test_data = [datum('r1', 'Cuenta', '`leo@example.test`'), ...Array.from({ length: 9 }, (_item, index) => datum(`x${index}`, 'Libro', `LIB-010${index}`))]
  render(outline, [used(datum('r1', 'Cuenta', '`leo@example.test`'), 'roles', 'lector')])
  await wrapper.get('[data-testid="requirement-used-search"]').setValue('lib-0103')
  const shown = wrapper.findAll('[data-testid^="requirement-used-"]').map(row => row.attributes('data-testid').slice(17))
  expect(shown.filter(id => /^(g|r|x)\d/.test(id))).toEqual(['r1', 'x3'])
  await wrapper.get('[data-testid="requirement-used-search"]').setValue('sin nada así')
  expect(wrapper.text()).toContain('Roles › Lector')
})

// Quien busca y pulsa Enter espera resultados, no guardar.
it('does not send with Enter in the search', () => {
  render(library({ general: Array.from({ length: 9 }, (_item, index) => datum(`g${index}`, 'Libro', `LIB-010${index}`)) }))
  const enter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
  wrapper.get('[data-testid="requirement-used-search"]').element.dispatchEvent(enter)
  expect(enter.defaultPrevented).toBe(true)
})

it('says that nothing matches a search', async () => {
  render(library({ general: Array.from({ length: 9 }, (_item, index) => datum(`g${index}`, 'Libro', `LIB-010${index}`)) }))
  await wrapper.get('[data-testid="requirement-used-search"]').setValue('inventario')
  expect(wrapper.get('[role="status"]').text()).toContain('Ningún dato coincide')
})

it('explains that there is nothing to choose', () => {
  const outline = library({ general: [] })
  outline.dimensions[0].subcategories[0].test_data = []
  render(outline)
  expect(wrapper.text()).toContain('Agrégalos en su nivel')
  expect(wrapper.get('[data-testid="requirement-used-save"]').attributes('disabled')).toBe('')
})

it('says why it could not save', async () => {
  render(library(), [], jest.fn().mockRejectedValue({ response: { status: 409, data: { detail: 'Los datos de prueba cambiaron.' } } }))
  await submit()
  expect(wrapper.get('[role="alert"]').text()).toBe('Los datos de prueba cambiaron.')
})

// Si otra persona cambió un dato, se ve lo que hay ahora, lo elegido sigue marcado y se puede guardar sin recargar la página.
it('takes what somebody else changed and keeps what was chosen', async () => {
  const stale = { response: { status: 409, data: { code: 'stale_test_data', detail: 'Los datos de prueba cambiaron.' } } }
  const save = jest.fn().mockRejectedValueOnce(stale).mockResolvedValue({})
  const now = library({ test_data_etag: 'v2', general: [datum('g2', 'Horario', 'De 8 a 18')] })
  render(library(), [used(datum('g1', 'Dirección', 'https://biblioteca.example.test'))], save, jest.fn(async () => { await wrapper.setProps({ outline: now }) }))
  await box('r1').setValue(true)
  await submit()
  expect(wrapper.get('[data-testid="requirement-used-changed"]').text()).toContain('menos lo que ya no está: Dirección')
  expect(document.activeElement).toBe(wrapper.get('[data-testid="requirement-used-changed"]').element)
  expect([box('r1').element.checked, box('g2').element.checked]).toEqual([true, false])
  await submit()
  expect(save).toHaveBeenLastCalledWith(expect.objectContaining({ if_match: 'v2', changes: [{ req_id: 'REQ-002', mode: 'point', ids: ['r1'] }] }))
  expect(wrapper.emitted('saved')).toHaveLength(1)
})

it('tells the conflict when what there is now cannot be read', async () => {
  const stale = { response: { status: 409, data: { code: 'stale_test_data', detail: 'Los datos de prueba cambiaron.' } } }
  render(library(), [], jest.fn().mockRejectedValue(stale), jest.fn().mockRejectedValue(new Error('sin red')))
  await submit()
  expect(wrapper.get('[role="alert"]').text()).toBe('Los datos de prueba cambiaron.')
})

it('asks before losing what was chosen', async () => {
  render()
  const cancel = () => wrapper.findAll('button').find(button => button.text() === 'Cancelar')
  await box('r1').setValue(true)
  await cancel().trigger('click')
  expect(wrapper.emitted('close')).toBeUndefined()
  await box('r1').setValue(false)
  await cancel().trigger('click')
  expect(wrapper.emitted('close')).toHaveLength(1)
})
