import { mount } from '@vue/test-utils'
import RequirementText from '~/components/requirements/outline/RequirementText.vue'
import RequirementCopy from '~/components/requirements/outline/RequirementCopy.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const writeText = jest.fn()
let wrapper
const render = (source, copyable = '') => { wrapper = mount(RequirementText, { props: { source, copyable } }) }
const copies = () => wrapper.findAllComponents(RequirementCopy).map(copy => [copy.props('kind'), copy.props('text')])

beforeEach(() => {
  global.useI18n = () => outlineI18n()
  writeText.mockReset().mockResolvedValue()
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Negrillas, listas, citas y tablas se pintan; ningún signo queda a la vista.
it('draws the usual formats', () => {
  render('Aparece **con su estante**\n\n1. Uno\n2. Dos\n   - detalle\n\n> Una cita\n\n| Sala | Piso |\n|---|---|\n| Infantil | 2 |')
  expect(wrapper.get('strong').text()).toBe('con su estante')
  expect(wrapper.findAll('ol > li')).toHaveLength(2)
  expect(wrapper.get('ol ul li').text()).toBe('detalle')
  expect(wrapper.get('blockquote').text()).toBe('Una cita')
  expect(wrapper.findAll('td').map(cell => cell.text())).toEqual(['Infantil', '2'])
  expect(wrapper.text()).not.toMatch(/\*\*|\|/)
})

it('keeps every line break', () => {
  render('Primera línea\nSegunda línea')
  expect(wrapper.findAll('br')).toHaveLength(1)
})

// El HTML escrito en un caso es texto: no crea elementos ni se pierde.
it('reads markup as text', () => {
  const markup = '<div style="position:fixed">Tapa</div> <img src=x onerror=alert(1)>'
  render(markup)
  expect(wrapper.text()).toBe(markup)
  expect(wrapper.find('img').exists()).toBe(false)
})

it('does not follow an unsafe link', () => {
  render('[Abrir](javascript:alert(1)) y [Catálogo](https://biblioteca.example.test)')
  expect(wrapper.findAll('a').map(link => link.attributes('href'))).toEqual(['https://biblioteca.example.test'])
  expect(wrapper.text()).toContain('Abrir')
})

// Un subtítulo del caso no entra en los títulos de la página.
it('draws a heading as a caption', () => {
  render('#### Condiciones\nDos reservas.')
  expect(wrapper.find('h4').exists()).toBe(false)
  expect(wrapper.get('p').text()).toBe('Condiciones')
})

// En un celular el correo pasa al renglón siguiente: el punto que lo separaba del nombre quedaba suelto. Al leer sin copiar, sigue ahí.
it.each([['targets', false], ['', true]])('with copy buttons «%s», the dot beside an email stays: %s', (copyable, stays) => {
  render('Ana Ruiz · `ana@example.test` · Lectores', copyable)
  expect(wrapper.text()).toMatch(/^Ana Ruiz .*ana@example\.test.*Lectores$/s)
  expect(wrapper.text().includes('·')).toBe(stays)
})

// Cada correo, enlace o código se copia solo, sin lo que lleva al lado.
it.each([
  ['Ana Ruiz · `ana@example.test` · Lectores', [['email', 'ana@example.test']]],
  ['Escribe a ana@example.test', [['email', 'ana@example.test']]],
  ['Entra a https://biblioteca.example.test/x_y', [['link', 'https://biblioteca.example.test/x_y']]],
  ['Usa `LIB-01` o `LIB-02`', [['code', 'LIB-01'], ['code', 'LIB-02']]],
  ['El jardín de al lado', [['value', 'El jardín de al lado']]],
  ['- **Título:** El jardín\n- **Autor**: Nora Gil', [['value', 'El jardín'], ['value', 'Nora Gil']]],
])('offers what can be copied from %s', (source, expected) => {
  render(source, 'all')
  expect(copies()).toEqual(expected)
})

it('offers only exact values in a note', () => {
  render('Está en el centro de pruebas, con `LIB-01`.', 'targets')
  expect(copies()).toEqual([['code', 'LIB-01']])
})

it('offers nothing while it only reads', () => {
  render('Escribe a `ana@example.test`')
  expect(copies()).toEqual([])
})

// El icono pasa a un visto y lo dice a quien no lo ve.
it('confirms a copied value', async () => {
  render('`ana@example.test`', 'all')
  await wrapper.get('button[aria-label="Copiar correo"]').trigger('click')
  await new Promise(process.nextTick)
  expect(writeText).toHaveBeenCalledWith('ana@example.test')
  expect(wrapper.get('[role="status"]').text()).toBe('Copiado')
  expect(wrapper.get('button').attributes('data-displayed-action')).toBe('complete')
})

it('says when the browser refuses to copy', async () => {
  writeText.mockRejectedValue(new Error('denied'))
  render('`ana@example.test`', 'all')
  await wrapper.get('button').trigger('click')
  await new Promise(process.nextTick)
  expect(wrapper.get('[role="status"]').text()).toBe('No se pudo copiar')
})
