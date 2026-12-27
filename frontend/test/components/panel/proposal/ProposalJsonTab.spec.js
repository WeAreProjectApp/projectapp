import { flushPromises, mount } from '@vue/test-utils'
import ProposalJsonTab from '~/components/panel/proposal/ProposalJsonTab.vue'

const mockStore = { isUpdating: false, exportProposalJSON: jest.fn(), updateProposalFromJSON: jest.fn() }
const mockNotify = { success: jest.fn(), error: jest.fn() }
jest.mock('~/stores/proposals', () => ({ useProposalStore: () => mockStore }))
jest.mock('~/composables/usePanelNotify', () => ({ usePanelNotify: () => mockNotify }))

const DOCUMENT = { schema_version: 1, markdown: '### REQ-001 — Buscar un libro', revision: 'r1' }
const LEAVES = 'Se retiran del levantamiento: REQ-003, «Prestar un ejemplar». Se borran datos de prueba de REQ-001. No se puede deshacer. Revísalo y confirma.'
const asked = { success: false, code: 'cases_confirmation_required', errors: { detail: LEAVES, preview_hash: 'h1', preview: {
  withdrawn: [{ req_id: 'REQ-003', title: 'Prestar un ejemplar', test_data: 1 }],
  test_data_removed: [{ req_id: 'REQ-001', label: 'Libro' }, { req_id: 'REQ-001', label: 'Sala' }],
} } }
let wrapper
const modal = () => wrapper.findComponent({ name: 'ConfirmModal' })
const confirm = async () => { modal().vm.$emit('confirm'); await flushPromises() }

async function applyImport() {
  await wrapper.get('[data-testid="proposal-import-json-textarea"]').setValue(JSON.stringify({ general: { clientName: 'Biblioteca' }, requirementsDiscovery: DOCUMENT }))
  await wrapper.findAll('button').find(button => button.text().includes('Aplicar JSON')).trigger('click')
  await confirm()
}

beforeEach(() => {
  jest.resetAllMocks()
  global.useI18n = () => ({ t: key => key })
  mockStore.exportProposalJSON.mockResolvedValue({ success: true, data: {} })
  wrapper = mount(ProposalJsonTab, {
    props: { proposal: { id: 12, title: 'Biblioteca', total_investment: 0, currency: 'COP' } },
    global: { stubs: { ConfirmModal: { name: 'ConfirmModal', props: ['modelValue', 'message'], template: '<i />' }, JsonStatsPanel: true, LegacyFormatWarning: true } },
  })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Un JSON que quita casos dice cuáles antes de tocarlos, y se confirma justo eso.
it('names what leaves the discovery before applying a document', async () => {
  mockStore.updateProposalFromJSON.mockResolvedValueOnce(asked).mockResolvedValueOnce({ success: true })
  await applyImport()
  expect(modal().props('message')).toBe(LEAVES)
  expect(wrapper.emitted('applied')).toBeUndefined()

  await confirm()
  expect(mockStore.updateProposalFromJSON.mock.calls[1][1].sections.requirementsDiscovery).toEqual({ ...DOCUMENT, confirm: true, preview_hash: 'h1' })
  expect(wrapper.emitted('applied')).toHaveLength(1)
})

// Nada sale del levantamiento, pero el cliente ya ve ese caso: también se dice antes.
it('says what the client is about to read before applying a document', async () => {
  const detail = 'Este cambio llega a la entrega «Préstamos». El cliente verá lo nuevo en REQ-001, en revisión. Revísalo y confirma.'
  mockStore.updateProposalFromJSON.mockResolvedValueOnce({ success: false, code: 'cases_confirmation_required', errors: { detail, preview_hash: 'h2', preview: { delivery: [] } } }).mockResolvedValueOnce({ success: true })
  await applyImport()
  expect(modal().props('message')).toBe(detail)
  await confirm()
  expect(wrapper.emitted('applied')).toHaveLength(1)
})

it('applies nothing when what leaves is not accepted', async () => {
  mockStore.updateProposalFromJSON.mockResolvedValue(asked)
  await applyImport()
  modal().vm.$emit('cancel')
  await flushPromises()
  expect(mockStore.updateProposalFromJSON).toHaveBeenCalledTimes(1)
  expect(mockNotify.success).not.toHaveBeenCalled()
})

it.each([
  ['the discovery changed', { code: 'stale_requirements_discovery', message: 'El levantamiento cambió.', errors: {} }],
  ['the client approved one of its cases', { code: 'case_approved', message: 'El cliente ya aprobó REQ-003.', errors: { detail: 'El cliente ya aprobó REQ-003.', code: 'case_approved', cases: ['REQ-003'] } }],
])('explains that %s', async (_why, answer) => {
  mockStore.updateProposalFromJSON.mockResolvedValue({ success: false, ...answer })
  await applyImport()
  expect(mockNotify.error).toHaveBeenCalledWith({ title: 'Error al aplicar el JSON.', detail: answer.message })
})
