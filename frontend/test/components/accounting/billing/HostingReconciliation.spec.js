import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import HostingReconciliation from '../../../../components/accounting/billing/HostingReconciliation.vue'
import hostingBilling from '../../../../locales/hostingBilling/es'

jest.mock('../../../../stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
}))

const { get_request, create_request } = require('../../../../stores/services/request_http')

const SAVED = 'Asociación guardada. Ya puedes volver a la cuenta de cobro.'
const REJECTED = { response: { data: { detail: 'El inventario cambió en otra sesión.' } } }

function answer(version) {
  return {
    data: {
      inventory: {
        version, project_name: 'Proyecto Aurora', hosting: null,
        subscriptions: [{ id: 90, plan: 'semiannual', status: 'active', billing_amount: '330000.00' }],
        accounting_sources: [], pending_account_ids: [], hosting_accounts: [], events: [],
      },
      overview: { subscription: null, accounting_sources: [], evidence_groups: [] },
      selection: null,
    },
  }
}

/** The preview always goes well; each apply answers with the next one of the list. */
function answerApplies(...applies) {
  create_request.mockImplementation((url) => (
    url.endsWith('?preview=1') ? Promise.resolve({ data: { decision: 'ready' } }) : applies.shift()()
  ))
}

async function mountPanel() {
  const wrapper = mount(HostingReconciliation, {
    props: { projectId: 7 },
    global: {
      plugins: [createI18n({ legacy: false, locale: 'es', messages: { es: { hostingBilling } } })],
      stubs: { NuxtLink: { template: '<a><slot /></a>' } },
    },
  })
  await flushPromises()
  return wrapper
}

const reason = (wrapper) => wrapper.get('form textarea')

async function previewAndApply(wrapper, text) {
  await reason(wrapper).setValue(text)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await wrapper.get('[data-testid="hosting-reconciliation-preview"] button').trigger('click')
}

describe('HostingReconciliation', () => {
  beforeAll(() => { global.useLocalePath = () => (path) => path })
  afterAll(() => { delete global.useLocalePath })

  beforeEach(() => {
    get_request.mockReset()
    create_request.mockReset()
    get_request.mockResolvedValueOnce(answer(4)).mockResolvedValue(answer(5))
  })

  // Bug caught: the notice of the previous link stays, so a rejected one reads as saved.
  it('shows a rejected link without the notice of the one saved before', async () => {
    answerApplies(() => Promise.resolve({}), () => Promise.reject(REJECTED))
    const wrapper = await mountPanel()

    await previewAndApply(wrapper, 'Primera asociación')
    await flushPromises()
    expect(wrapper.get('[role="status"]').text()).toBe(SAVED)

    await previewAndApply(wrapper, 'Segunda asociación')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toBe('El inventario cambió en otra sesión.')
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
  })

  // Bug caught: the paid cycles to choose from came out with their stored date («2026-01-02»).
  it('dates each paid cycle the way the panel does', async () => {
    const { data } = answer(4)
    const hosting = { subscription_id: null, hosting_record_ids: [1], operational_record_id: null }
    const cycle = { id: 10, hosting_record_id: 1, paid_at: '2026-01-02', amount: '550002.00' }
    get_request.mockReset()
    get_request.mockResolvedValue({ data: {
      ...data,
      inventory: { ...data.inventory, hosting },
      overview: { ...data.overview, accounting_sources: [{ cycles: [cycle] }] },
    } })

    const wrapper = await mountPanel()

    expect(wrapper.text()).toContain('#10 · origen #1 · Vie, 2 ene 2026 · 550002.00')
  })

  // Bug caught: the link is saved, the screen keeps the old version in silence, and the next try is a conflict.
  it('refreshes the inventory when the team types while the link is being saved', async () => {
    let finish
    answerApplies(() => new Promise((resolve) => { finish = resolve }))
    const wrapper = await mountPanel()
    await previewAndApply(wrapper, 'Primera asociación')

    await reason(wrapper).setValue('Primera asociación, revisada')
    finish({})
    await flushPromises()

    expect(wrapper.get('[role="status"]').text()).toBe(SAVED)
    expect(wrapper.text()).toContain('Proyecto Aurora · versión 5')
  })

  // Bug caught: typing while the link is being saved hides that the server rejected it.
  it('says that the link was rejected even if the team typed meanwhile', async () => {
    let fail
    answerApplies(() => new Promise((_resolve, reject) => { fail = reject }))
    const wrapper = await mountPanel()
    await previewAndApply(wrapper, 'Primera asociación')

    await reason(wrapper).setValue('Primera asociación, revisada')
    fail(REJECTED)
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toBe('El inventario cambió en otra sesión.')
    expect(reason(wrapper).element.value).toBe('Primera asociación, revisada')
  })
})
