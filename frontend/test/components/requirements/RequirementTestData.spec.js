import { mount } from '@vue/test-utils'
import RequirementTestData from '~/components/requirements/outline/RequirementTestData.vue'
import RequirementCopy from '~/components/requirements/outline/RequirementCopy.vue'
import { datum, outlineI18n } from '../../helpers/requirementOutline'

let wrapper
const render = (entries, props = {}) => {
  wrapper = mount(RequirementTestData, { props: { title: 'Datos de prueba de Lector', entries, ...props } })
}
beforeEach(() => { global.useI18n = () => outlineI18n() })
afterEach(() => { wrapper.unmount(); delete global.useI18n })

it('gives each account its own block', () => {
  render([datum('a', 'Cuenta', 'Ana'), datum('b', 'Dónde', 'Sala'), datum('c', 'Cuenta', 'Leo', { group: 2 })])
  const groups = wrapper.findAll('[data-testid="requirement-data-group"]')
  expect(groups.map(group => group.findAll('dt').map(name => name.text()))).toEqual([['Cuenta', 'Dónde'], ['Cuenta']])
})

it('names repeated data once', () => {
  render([datum('a', 'Reservar una sala', 'Ana'), datum('b', 'Reservar una sala', 'Leo')])
  expect(wrapper.findAll('dt')).toHaveLength(1)
  expect(wrapper.findAll('dd')).toHaveLength(2)
})

// Seis datos se ven de entrada; con más, el recuadro espera cerrado.
it.each([[6, true], [7, false]])('with %i data starts open: %s', (total, open) => {
  render(Array.from({ length: total }, (_item, index) => datum(`d${index}`, `Libro ${index}`, 'x')))
  expect(wrapper.find('dl').exists()).toBe(open)
})

it('unfolds a long box from its title', async () => {
  render(Array.from({ length: 7 }, (_item, index) => datum(`d${index}`, `Libro ${index}`, 'x')), { level: 3 })
  const toggle = wrapper.get('h3 button')
  await toggle.trigger('click')
  expect(toggle.attributes('aria-expanded')).toBe('true')
  expect(wrapper.findAll('dt')).toHaveLength(7)
})

it('marks what the requirement replaces', () => {
  render([datum('a', 'Cuenta', 'Ana'), datum('b', 'Sala', 'Infantil')], { overridden: ['a'] })
  expect(wrapper.get('[data-entry="a"]').text()).toContain('Este caso usa el suyo')
  expect(wrapper.get('[data-entry="b"]').text()).not.toContain('Este caso usa el suyo')
})

// Una nota sobre la contraseña es sólo texto: ni asteriscos, ni ojo, ni copiar.
it('reads a note about a password as text', () => {
  render([datum('a', 'Contraseña', 'Está en el centro de pruebas')])
  expect(wrapper.text()).toContain('Está en el centro de pruebas')
  expect(wrapper.findAll('button')).toHaveLength(0)
})

it('separates the account from its password', () => {
  render([datum('a', 'Cuenta', 'Ana · `ana@example.test`', { has_password: true })], { reveal: jest.fn() })
  expect(wrapper.findAllComponents(RequirementCopy).map(copy => copy.props('text'))).toEqual(['ana@example.test'])
  expect(wrapper.findAll('button').map(button => button.attributes('aria-label'))).toEqual([
    'Copiar correo', 'Ver contraseña', 'Copiar contraseña'])
})
