import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import AgreementForm from '../../components/Financing/AgreementForm.vue'
import { useFinancingAgreementsStore } from '../../stores/financing_agreements'

jest.mock('../../stores/services/request_http', () => ({
  create_request: jest.fn(),
  get_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}))

jest.mock('../../composables/useMarkdownPreview', () => ({
  useMarkdownPreview: () => ({ parseMarkdown: (markdown) => markdown }),
}))

const { get_request } = require('../../stores/services/request_http')

global.useI18n = jest.fn(() => ({ locale: { value: 'es-co' }, t: (key) => key }))

const ANA = {
  id: 5,
  name: 'Ana Semilla',
  company: 'Semilla SAS',
  email: 'ana@semilla.co',
  phone: '3001112233',
  nit: '900111222',
  cedula: '',
  is_email_placeholder: false,
}
// Un cliente recién creado: todavía no tiene correo, teléfono ni identificación.
const BETO = {
  id: 9,
  name: 'Beto Ruiz',
  company: '',
  email: 'cliente_9@temp.example.com',
  phone: '',
  nit: '',
  cedula: '',
  is_email_placeholder: true,
}
const BETO_FIELDS = {
  client_id: 9,
  client_full_name: 'Beto Ruiz',
  client_company: '',
  client_id_type: '',
  client_id_number: '',
  client_email: '',
  client_phone: '',
}

const CONTEXTS = {
  5: {
    client: {
      name: 'Ana Semilla', company: 'Semilla SAS', id_type: 'NIT', id_number: '900111222',
      email: 'ana@semilla.co', phone: '3001112233',
    },
    proposals: [
      { id: 31, title: 'Tienda de Ana', total_investment: '24000000.00', currency: 'USD' },
      { id: 33, title: 'Portal de Ana', total_investment: '7000000.00', currency: 'COP' },
    ],
    projects: [],
  },
  9: {
    client: { name: 'Beto Ruiz', company: '', id_type: '', id_number: '', email: '', phone: '' },
    proposals: [{ id: 32, title: 'Catálogo de Beto', total_investment: '9000000.00', currency: 'COP' }],
    projects: [],
  },
}

const control = (name) => ({
  name,
  props: ['modelValue', 'options'],
  emits: ['update:modelValue'],
  template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)">',
})

/** Answer each client's context with its own data unless the test says otherwise. */
function answerContexts(answers = {}) {
  get_request.mockImplementation((url) => {
    const id = Number(url.split('client_id=')[1])
    return answers[id] ? answers[id]() : Promise.resolve({ data: CONTEXTS[id] })
  })
}

/** `lastSeen` is what the store keeps of the client that was open before. */
function mountForm(lastSeen = null) {
  const pinia = createPinia()
  setActivePinia(pinia)
  useFinancingAgreementsStore().clientContext = lastSeen
  return mount(AgreementForm, {
    global: {
      plugins: [pinia],
      stubs: {
        ClientAutocomplete: { name: 'ClientAutocomplete', emits: ['select', 'create-new'], template: '<div />' },
        InstallmentScheduleEditor: true,
        BaseFormField: { template: '<label><slot :invalid="false" error-id="" /></label>' },
        BaseAlert: { template: '<div><slot /></div>' },
        BaseInput: control('BaseInput'),
        BaseTextarea: control('BaseTextarea'),
        BaseSelect: control('BaseSelect'),
        BaseSegmented: control('BaseSegmented'),
      },
    },
  })
}

async function pick(wrapper, client) {
  wrapper.findComponent({ name: 'ClientAutocomplete' }).vm.$emit('select', client)
  await flushPromises()
}

const selects = (wrapper) => wrapper.findAllComponents({ name: 'BaseSelect' })
const offered = (wrapper) => selects(wrapper)
  .flatMap((select) => select.props('options').map((option) => option.label))

async function choose(wrapper, label) {
  const select = selects(wrapper)
    .find((item) => item.props('options').some((option) => option.label === label))
  const { value } = select.props('options').find((option) => option.label === label)
  select.vm.$emit('update:modelValue', value)
  await flushPromises()
}

async function submitted(wrapper) {
  await wrapper.find('form').trigger('submit')
  return wrapper.emitted('submit')[0][0]
}

describe('AgreementForm, when the client changes', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    answerContexts()
  })

  // Falla si un otrosí nuevo, todavía sin cliente, ofrece las propuestas del último cliente que se vio.
  it('offers no proposal before a client is chosen', async () => {
    const wrapper = mountForm(CONTEXTS[5])
    await flushPromises()

    expect(offered(wrapper)).toContain('financing.agreement.form.noProposal')
    expect(offered(wrapper)).not.toContain('Tienda de Ana')
  })

  // Falla si, por un corte de red, el contrato de un cliente sale con el documento y el correo del anterior.
  it('names the new client even when its data cannot be loaded', async () => {
    answerContexts({ 9: () => Promise.reject(new Error('sin red')) })
    const wrapper = mountForm()

    await pick(wrapper, ANA)
    await pick(wrapper, BETO)

    expect(await submitted(wrapper)).toMatchObject(BETO_FIELDS)
    expect(offered(wrapper)).not.toContain('Tienda de Ana')
  })

  // Falla si la respuesta del primer cliente, que llegó tarde, pisa al que quedó elegido.
  it('ignores the late answer of a client that was replaced', async () => {
    let answerAna
    answerContexts({ 5: () => new Promise((resolve) => { answerAna = resolve }) })
    const wrapper = mountForm()
    await pick(wrapper, ANA)
    await pick(wrapper, BETO)

    answerAna({ data: CONTEXTS[5] })
    await flushPromises()

    expect(await submitted(wrapper)).toMatchObject(BETO_FIELDS)
    expect(offered(wrapper)).toContain('Catálogo de Beto')
    expect(offered(wrapper)).not.toContain('Tienda de Ana')
  })

  // Falla si el contrato de un cliente queda con el nombre, el valor o la moneda de la propuesta del anterior.
  it('takes the project and its value from the proposal of the new client', async () => {
    const wrapper = mountForm()
    await pick(wrapper, ANA)
    await choose(wrapper, 'Tienda de Ana')

    await pick(wrapper, BETO)
    await choose(wrapper, 'Catálogo de Beto')

    expect(await submitted(wrapper)).toMatchObject({
      source_proposal_id: 32,
      project_name: 'Catálogo de Beto',
      total_value: '9000000.00',
      currency: 'COP',
    })
  })

  // Falla si cambiar de cliente borra lo que el operador ya había escrito del contrato.
  it('keeps the project name typed over the one of the proposal', async () => {
    const wrapper = mountForm()
    await pick(wrapper, ANA)
    await choose(wrapper, 'Tienda de Ana')
    await wrapper.get('[data-testid="financing-project-name"]').setValue('Renovación 2027')

    await pick(wrapper, BETO)

    expect(await submitted(wrapper)).toMatchObject({
      project_name: 'Renovación 2027',
      total_value: '',
      currency: 'COP',
    })
  })

  // Falla si, con el mismo cliente, el valor sigue siendo el de la primera propuesta elegida.
  it('takes the value of the last proposal chosen', async () => {
    const wrapper = mountForm()
    await pick(wrapper, ANA)

    await choose(wrapper, 'Tienda de Ana')
    await choose(wrapper, 'Portal de Ana')

    expect(await submitted(wrapper)).toMatchObject({
      project_name: 'Portal de Ana',
      total_value: '7000000.00',
      currency: 'COP',
    })
  })
})
