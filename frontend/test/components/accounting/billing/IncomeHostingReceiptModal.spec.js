import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import IncomeHostingReceiptModal from '../../../../components/accounting/billing/IncomeHostingReceiptModal.vue'
import BaseModal from '../../../../components/base/BaseModal.vue'
import hostingBilling from '../../../../locales/hostingBilling/es'
import { get_request } from '../../../../stores/services/request_http'

jest.mock('../../../../stores/services/request_http', () => ({ get_request: jest.fn() }))

describe('IncomeHostingReceiptModal', () => {
  // Falla si la ventana queda sin un botón para salir: en un celular ocupa toda la pantalla y no hay afuera.
  it('closes from its own button, also while the payment loads', async () => {
    get_request.mockReturnValue(new Promise(() => {}))
    const i18n = createI18n({ legacy: false, locale: 'es', messages: { es: { hostingBilling } } })
    const wrapper = mount(IncomeHostingReceiptModal, {
      props: { income: { id: 31, project: 7 } },
      global: { plugins: [i18n], components: { BaseModal }, stubs: { teleport: true } },
    })
    await flushPromises()

    await wrapper.findAll('button').find((button) => button.text() === 'Cerrar').trigger('click')

    expect(wrapper.emitted('close')).toHaveLength(1)
    wrapper.unmount()
  })
})
