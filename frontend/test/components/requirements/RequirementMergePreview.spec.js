import { mount } from '@vue/test-utils'
import RequirementMergePreview from '~/components/requirements/RequirementMergePreview.vue'

const TEST_DATA = { moved: 2, repeated: 0, only_password_differs: [] }
let wrapper
const render = (preview) => {
  wrapper = mount(RequirementMergePreview, { props: { preview: { incoming: [], collisions: [], ...preview } } })
}
afterEach(() => wrapper.unmount())

it('confirms the categories that join the project', () => {
  render({ incoming: [{ key: 'roles' }], collisions: [{ key: 'roles', incoming: 'Roles', existing: 'Perfiles', subcategories: ['Lector'] }] })
  expect(wrapper.get('li').text().split(/\s+/).join(' ')).toBe('Roles → Perfiles (roles) · Lector')
  expect(wrapper.get('label').text()).toBe('Confirmo la fusión del catálogo (1 categorías)')
})

// Sin categorías no hay fusión que confirmar: sólo pasan los datos generales.
it('confirms only the data when no category arrives', () => {
  render({ test_data: TEST_DATA })
  expect(wrapper.get('h3').text()).toBe('Datos de prueba generales del levantamiento')
  expect(wrapper.text()).toContain('Datos de prueba que se agregan al destino: 2.')
  expect(wrapper.get('label').text()).toBe('Confirmo que estos datos pasan al proyecto')
  expect(wrapper.text()).not.toMatch(/fusión|categorías/)
})

it('tells its form when somebody confirms', async () => {
  render({ test_data: TEST_DATA })
  await wrapper.get('input[type="checkbox"]').setValue(true)
  expect(wrapper.emitted('update:modelValue')).toEqual([[true]])
})
