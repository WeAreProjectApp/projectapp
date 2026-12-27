import { mount } from '@vue/test-utils'
import DeliveryReviewForm from '../../../components/platform/delivery/DeliveryReviewForm.vue'
import DeliveryDocumentPicker from '../../../components/platform/delivery/DeliveryDocumentPicker.vue'
import VoiceReportInput from '../../../components/platform/VoiceReportInput.vue'
import spanish from '../../../locales/platformDelivery/es'
import english from '../../../locales/platformDelivery/en'

const createRequirement = (overrides = {}) => ({ id: 20, title: 'Check the invoice', version: 2, review_status: 'in_review', guide: { environment: 'Client test site' }, ...overrides })
const createStage = (overrides = {}) => ({ id: 11, title: 'Invoice review', requirements: [createRequirement(), createRequirement({ id: 21, title: 'Check email', review_status: 'approved' }), createRequirement({ id: 22, title: 'Check totals' })], ...overrides })
const translate = (messages, key) => key.split('.').slice(1).reduce((value, part) => value?.[part], messages) || key

describe('Client requirement review', () => {
  const wrappers = []
  beforeEach(() => { global.useI18n = () => ({ t: (key) => translate(spanish, key) }) })
  afterEach(() => { wrappers.forEach((wrapper) => wrapper.unmount()); wrappers.length = 0; delete global.useI18n })
  const renderForm = (props = {}) => {
    const wrapper = mount(DeliveryReviewForm, {
      props: { projectId: 1, stage: createStage(), ...props },
      attachTo: document.body, // The focus only moves inside the page.
      global: {
        stubs: {
          VoiceReportInput: true,
          NuxtLink: { template: '<a><slot /></a>' },
          BaseChoiceSelect: {
            props: ['modelValue', 'options'],
            emits: ['update:modelValue'],
            template: '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value)"><option v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</option></select>',
          },
        },
      },
    })
    wrappers.push(wrapper)
    return wrapper
  }

  it('submits only the requirement the client approved', async () => {
    const wrapper = renderForm()
    await wrapper.get('[data-testid="delivery-review-decision-20"]').setValue('approved')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')[0][0].decisions).toEqual([{ requirement_id: 20, version: 2, decision: 'approved', message: '', environment: 'Client test site' }])
  })

  it('keeps an earlier approval outside the editable results', () => {
    const wrapper = renderForm()
    expect(wrapper.find('[data-testid="delivery-review-decision-21"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="delivery-review-requirement-21"]').text()).toContain('Conformidad conservada')
  })

  it('requires an observation when a client objects', async () => {
    const wrapper = renderForm()
    await wrapper.get('[data-testid="delivery-review-decision-20"]').setValue('objected')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.text()).toContain('Describe el motivo de la objeción o rechazo.')
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  // Fails if an observation dictated without choosing a result is dropped in silence
  // when the client sends the results of the other requirements.
  it('asks for a result before leaving a dictated observation out', async () => {
    const wrapper = renderForm()
    const [firstRequirementVoice] = wrapper.findAllComponents(VoiceReportInput)
    firstRequirementVoice.vm.$emit('apply', { message: 'El total de la factura no cuadra' })
    await wrapper.get('[data-testid="delivery-review-decision-22"]').setValue('approved')

    await wrapper.get('form').trigger('submit')

    expect(wrapper.emitted('submit')).toBeUndefined()
    expect(wrapper.get('[data-testid="delivery-review-message-20"]').element.value).toBe('El total de la factura no cuadra')
    expect(wrapper.get('[data-testid="delivery-review-requirement-20"]').text()).toContain('Elige un resultado para enviar esta observación')
  })

  // Fails if the client presses Send at the end of the form and nothing seems to happen.
  // The stage shows 22 above 20: the first one to complete is the first on the screen, not the oldest.
  it('takes the client to the first requirement that needs a reason', async () => {
    const wrapper = renderForm({ stage: createStage({ requirements: [createRequirement({ id: 22 }), createRequirement({ id: 20 })] }) })
    await wrapper.get('[data-testid="delivery-review-decision-20"]').setValue('rejected')
    await wrapper.get('[data-testid="delivery-review-decision-22"]').setValue('objected')

    await wrapper.get('form').trigger('submit')

    expect(document.activeElement.id).toBe('review-message-22')
  })

  // Fails if sending the form without any result leaves the notice out of sight, at the top,
  // or if that notice still shows an earlier refusal of the server.
  it('takes the client to the notice when no result was chosen', async () => {
    const wrapper = renderForm({ error: 'No se pudo guardar el reporte.' })

    await wrapper.get('form').trigger('submit')

    const notice = wrapper.get('[role="alert"]')
    expect(notice.text()).toBe('Selecciona un resultado para al menos un requerimiento.')
    expect(document.activeElement).toBe(notice.element)
  })

  it('keeps an objected requirement out of the current decisions', () => {
    const wrapper = renderForm({ stage: createStage({ requirements: [createRequirement({ review_status: 'objected' })] }) })
    expect(wrapper.find('[data-testid="delivery-review-decision-20"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('El equipo abrirá una nueva ronda')
  })

  it('records the reason for a rejected result', async () => {
    const wrapper = renderForm()
    await wrapper.get('[data-testid="delivery-review-decision-20"]').setValue('rejected')
    await wrapper.get('[data-testid="delivery-review-message-20"]').setValue('Invoice has the wrong total')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')[0][0].decisions[0]).toEqual(expect.objectContaining({ decision: 'rejected', message: 'Invoice has the wrong total' }))
  })

  it.each([
    ['es-CO', spanish, 'Cliente que aprobó'],
    ['en-US', english, 'Client who approved'],
  ])('labels the historical approver in %s', (_locale, messages, expectedLabel) => {
    global.useI18n = () => ({ t: (key) => translate(messages, key) })
    const wrapper = renderForm({ historical: true })

    expect(wrapper.get('label[for="delivery-historical-reviewer"]').text()).toContain(expectedLabel)
  })

  it('requires client evidence for a historical approval', async () => {
    const wrapper = renderForm({ historical: true })
    await wrapper.get('[data-testid="delivery-review-decision-20"]').setValue('approved')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.text()).toContain('Transcribe la conformidad expresa del cliente')
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  it('links a selected evidence document to a historical approval', async () => {
    const wrapper = renderForm({ historical: true, documents: [{ id: 8, title: 'Client email approval' }], evidenceMessages: [{ id: 4, subject: 'Conformidad', original_reviewer: 'Client', content: 'Conforme con las facturas.' }] })
    await wrapper.get('[data-testid="delivery-review-decision-20"]').setValue('approved')
    await wrapper.get('[data-testid="delivery-historical-source"]').setValue('4')
    await wrapper.get('[data-testid="delivery-review-report-message"]').setValue('Conforme con las facturas.')
    await wrapper.get('[data-testid="delivery-historical-client-statement"] input').setValue(true)
    await wrapper.findComponent(DeliveryDocumentPicker).get('input').setValue(true)
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')[0][0].evidence_document_ids).toEqual([8])
  })
})
