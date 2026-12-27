import { flushPromises, mount } from '@vue/test-utils'
import RequirementVersions from '~/components/panel/proposal/RequirementVersions.vue'
import { datum, outlineI18n, requirement } from '../../../helpers/requirementOutline'

const version = (number, extra = {}) => ({
  number, title: 'Reservar un libro', description: `Texto de la versión ${number}.`, roles: [], workflows: [], expected_result: '', change_note: '',
  created_by: 'Laura Gil', created_at: '2026-12-20T15:00:00Z', approved: false, answers: [], test_data: [], parts: [], ...extra,
})
let wrapper
async function render(read) {
  global.useI18n = () => outlineI18n()
  wrapper = mount(RequirementVersions, { props: { requirement: requirement('REQ-002', 'Reservar un libro'), read }, global: { stubs: { teleport: true } } })
  await flushPromises()
}
const at = number => wrapper.get(`[data-testid="requirement-version-${number}"]`)
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// De la más nueva a la primera: por qué cambió, quién la escribió y qué respondió el cliente.
it('tells the story of a case', async () => {
  await render(jest.fn().mockResolvedValue({ in_force: 2, versions: [
    version(2, { change_note: 'La biblioteca bajó el plazo.', parts: ['expected_result', 'test_data'] }),
    version(1, { approved: true, answers: [{ decision: 'objected', by: 'Nora Díaz', at: '2026-12-18T15:00:00Z', message: 'Falta el plazo.' }, { decision: 'approved', by: 'Nora Díaz', at: '2026-12-19T15:00:00Z', message: '' }] })] }))
  expect(at(2).text()).toContain('Vigente')
  expect(at(2).text()).toContain('Por qué cambió: La biblioteca bajó el plazo.')
  expect(at(2).text()).toContain('Qué cambió: el resultado esperado y sus datos de prueba')
  expect([2, 1].map(number => at(number).get('summary').text())).toEqual(['Ver lo que dice', 'Ver lo que decía'])
  expect(at(1).text()).toContain('Aprobada')
  expect(at(1).findAll('dt').map(name => name.text())).toEqual(['La escribió:', 'Le puso observaciones Nora Díaz:', 'La aprobó Nora Díaz:'])
  expect(at(1).text()).toContain('Vie, 18 dic 2026 · Falta el plazo.')
})

// Cada una conserva su texto y sus datos. Una contraseña se anuncia y no se puede ver desde aquí.
it('keeps the text and the data of each one', async () => {
  await render(jest.fn().mockResolvedValue({ in_force: 1, versions: [version(1, { test_data: [datum('d1', 'Cuenta', 'Ana', { has_password: true })] })] }))
  expect(at(1).text()).toContain('Texto de la versión 1.')
  expect(at(1).get('[data-testid="requirement-test-data"]').text()).toContain('Ana')
})

it('recovers after a failure', async () => {
  const read = jest.fn().mockRejectedValueOnce(new Error('sin red')).mockResolvedValue({ in_force: 1, versions: [version(1)] })
  await render(read)
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(read).toHaveBeenLastCalledWith('REQ-002')
  expect(at(1).exists()).toBe(true)
})
