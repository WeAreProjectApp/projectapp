import { flushPromises, mount } from '@vue/test-utils'
import RequirementUsedDataEditor from '~/components/panel/proposal/RequirementUsedDataEditor.vue'
import { datum, library, used } from '../../../helpers/requirementOutline'

let wrapper
function render(outline = library(), uses = [], save = jest.fn().mockResolvedValue({})) {
  wrapper = mount(RequirementUsedDataEditor, { props: { requirement: { ...outline.requirements[1], uses }, outline, save }, attachTo: document.body, global: { stubs: { teleport: true } } })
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
