import { mount, flushPromises } from '@vue/test-utils';
import { setActivePinia, createPinia } from 'pinia';
import HostingFormModal from '../../../components/accounting/HostingFormModal.vue';
import { useProposalClientsStore } from '../../../stores/proposal_clients';
import BaseFormField from '../../../components/base/BaseFormField.vue';
import BaseInput from '../../../components/base/BaseInput.vue';
import BaseSegmented from '../../../components/base/BaseSegmented.vue';

jest.mock('../../../stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}));

const { get_request, create_request } = require('../../../stores/services/request_http');

const ClientAutocompleteStub = {
  name: 'ClientAutocomplete',
  props: ['modelValue', 'initialLabel', 'testId'],
  emits: ['update:modelValue', 'select', 'create-new'],
  template: '<div data-testid="client-autocomplete-stub" />',
};

const CLIENT = {
  id: 5,
  name: 'Daniel Felipe Corredor',
  company: 'MIMITTOS',
  email: 'arq.daniel@example.com',
  nit: '901234567',
  cedula: '',
  is_email_placeholder: false,
};

const LEGACY_RECORD = {
  id: 1,
  client: null,
  client_display_name: '',
  client_name: 'Jimmy & Daniel - Mimittos',
  client_email: '',
  client_contact_name: '',
  client_identification: '',
  domain_url: 'https://mimittos.com/',
  monthly_value: '19440.00',
  payment_modality: 'quarterly',
  benefit: '',
  valid_from: '2026-02-01',
  valid_to: '2026-11-01',
  payment_per_cycle: '58320.00',
  is_active: true,
  notes: '',
};

function mountModal(props = {}) {
  const pinia = createPinia();
  setActivePinia(pinia);
  return mount(HostingFormModal, {
    props: { open: true, saving: false, ...props },
    global: {
      plugins: [pinia],
      components: { BaseFormField, BaseInput, BaseSegmented },
      stubs: {
        ClientAutocomplete: ClientAutocompleteStub,
        Teleport: { template: '<div><slot /></div>' },
        Transition: { template: '<div><slot /></div>' },
        BaseModal: {
          props: ['modelValue', 'size'],
          emits: ['close'],
          template: '<div v-if="modelValue"><slot /><slot name="footer" /></div>',
        },
        BaseCurrencyInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input type="text" inputmode="numeric" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        BaseTextarea: {
          props: ['modelValue', 'rows'],
          emits: ['update:modelValue'],
          template:
            '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        BaseSelect: {
          name: 'BaseSelect',
          props: ['modelValue', 'options'],
          emits: ['update:modelValue'],
          template: '<select :value="modelValue"><option v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</option></select>',
        },
        BaseToggle: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<input type="checkbox" :checked="modelValue" />',
        },
        BaseButton: {
          props: ['variant', 'size', 'disabled', 'type'],
          template:
            '<button :type="type || \'button\'" :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
        },
      },
    },
  });
}

describe('HostingFormModal', () => {
  function expectDescribedError(wrapper, testId, message) {
    const control = wrapper.get(`[data-testid="${testId}"]`);
    const errorId = control.attributes('aria-describedby');
    const error = wrapper.findAll('[role="alert"]')
      .find((node) => node.attributes('id') === errorId);
    expect(control.attributes('aria-invalid')).toBe('true');
    expect(error.exists()).toBe(true);
    expect(error.text()).toBe(message);
  }
  beforeEach(() => {
    jest.clearAllMocks();
    get_request.mockResolvedValue({ data: [CLIENT] });
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('sends the client alongside the billing snapshot', async () => {
    const wrapper = mountModal();
    await flushPromises();

    wrapper.findComponent(ClientAutocompleteStub).vm.$emit('select', CLIENT);
    await flushPromises();
    await wrapper.find('[data-testid="hosting-form-monthly"]').setValue('19440');

    await wrapper.find('form').trigger('submit');

    const payload = wrapper.emitted('submit')[0][0];
    expect(payload.client).toBe(5);
    // The snapshot is seeded from the profile so the cuenta de cobro prints
    // something even if the operator types nothing else.
    expect(payload.client_name).toBe('MIMITTOS');
    expect(payload.client_email).toBe('arq.daniel@example.com');
    expect(payload.client_identification).toBe('901234567');
    expect(payload.payment_modality).toBe('quarterly');
  });

  it('offers only quarterly, semiannual and nine-month periodicities', () => {
    const wrapper = mountModal();

    expect(wrapper.findComponent({ name: 'BaseSelect' }).props('options')).toEqual([
      { value: 'quarterly', label: 'Trimestral' },
      { value: 'semiannual', label: 'Semestral' },
      { value: 'nine_month', label: 'Cada 9 meses' },
    ]);
  });

  it('keeps an existing annual modality readable only while editing history', async () => {
    const wrapper = mountModal({
      record: { ...LEGACY_RECORD, payment_modality: 'annual' },
    });
    await flushPromises();

    expect(wrapper.findComponent({ name: 'BaseSelect' }).props('options')).toEqual([
      { value: 'quarterly', label: 'Trimestral' },
      { value: 'semiannual', label: 'Semestral' },
      { value: 'nine_month', label: 'Cada 9 meses' },
      { value: 'annual', label: 'Anual (histórico)' },
    ]);
  });

  it('never overwrites what the operator already typed', async () => {
    const wrapper = mountModal();
    await flushPromises();

    await wrapper.find('[data-testid="hosting-form-client-name"]').setValue('Facturar a Otro');
    await wrapper.find('[data-testid="hosting-form-client-email"]').setValue('pagos@otro.co');
    wrapper.findComponent(ClientAutocompleteStub).vm.$emit('select', CLIENT);
    await flushPromises();

    await wrapper.find('form').trigger('submit');

    const payload = wrapper.emitted('submit')[0][0];
    expect(payload.client_name).toBe('Facturar a Otro');
    expect(payload.client_email).toBe('pagos@otro.co');
  });

  describe('when the client changes', () => {
    // Un cliente recién creado: no tiene correo, empresa ni identificación.
    const BARE_CLIENT = {
      id: 9,
      name: 'Beto Ruiz',
      company: '',
      email: 'cliente_9@temp.example.com',
      nit: '',
      cedula: '',
      is_email_placeholder: true,
    };
    const BARE_BILLING = {
      client_name: 'Beto Ruiz',
      client_email: '',
      client_contact_name: 'Beto Ruiz',
      client_identification: '',
    };
    const SAVED_BILLING = {
      client_name: 'MIMITTOS',
      client_email: 'pagos@mimittos.example',
      client_contact_name: 'Daniel Felipe Corredor',
      client_identification: '901234567',
    };
    const LINKED_RECORD = {
      ...LEGACY_RECORD,
      ...SAVED_BILLING,
      client: CLIENT.id,
      client_display_name: CLIENT.name,
    };

    function shownBilling(wrapper) {
      const value = (testId) => wrapper.get(`[data-testid="${testId}"]`).element.value;
      return {
        client_name: value('hosting-form-client-name'),
        client_email: value('hosting-form-client-email'),
        client_contact_name: value('hosting-form-contact'),
        client_identification: value('hosting-form-identification'),
      };
    }

    async function pick(wrapper, client) {
      wrapper.findComponent(ClientAutocompleteStub).vm.$emit('select', client);
      await flushPromises();
    }

    // Falla si los datos del cliente anterior siguen en pantalla o viajan al guardar.
    it('replaces the saved billing data, blanks included', async () => {
      const wrapper = mountModal({ record: LINKED_RECORD });
      await flushPromises();

      await pick(wrapper, BARE_CLIENT);
      await wrapper.find('form').trigger('submit');

      expect(shownBilling(wrapper)).toEqual(BARE_BILLING);
      expect(wrapper.emitted('submit')[0][0]).toMatchObject({ client: 9, ...BARE_BILLING });
    });

    // Falla si al lado de una cédula personal se escribe la marca en vez del nombre de la persona.
    it('bills a person under their own name, not under their brand', async () => {
      const wrapper = mountModal({ record: LINKED_RECORD });
      await flushPromises();

      await pick(wrapper, { ...BARE_CLIENT, company: 'Café del Beto', cedula: '10203040' });

      expect(shownBilling(wrapper)).toEqual({ ...BARE_BILLING, client_identification: '10203040' });
    });

    // Falla si un hosting nuevo conserva los datos del primer cliente que se eligió.
    it('replaces the data a previous pick filled in', async () => {
      const wrapper = mountModal();
      await flushPromises();

      await pick(wrapper, CLIENT);
      await pick(wrapper, BARE_CLIENT);

      expect(shownBilling(wrapper)).toEqual(BARE_BILLING);
    });

    // Falla si cambiar de cliente borra el correo que el operador acaba de escribir.
    it('keeps the email typed over the picked one', async () => {
      const wrapper = mountModal();
      await flushPromises();
      await pick(wrapper, CLIENT);
      await wrapper.get('[data-testid="hosting-form-client-email"]').setValue('pagos@otro.co');

      await pick(wrapper, BARE_CLIENT);

      expect(shownBilling(wrapper)).toEqual({ ...BARE_BILLING, client_email: 'pagos@otro.co' });
    });

    // Falla si volver al cliente del registro pierde el correo de facturación que tenía guardado.
    it('brings the saved data back with the client of the record', async () => {
      const wrapper = mountModal({ record: LINKED_RECORD });
      await flushPromises();

      await pick(wrapper, BARE_CLIENT);
      await pick(wrapper, CLIENT);

      expect(shownBilling(wrapper)).toEqual(SAVED_BILLING);
    });

    // Falla si quitar al cliente deja sus datos en un hosting nuevo.
    it('undoes the pick when the client is cleared', async () => {
      const wrapper = mountModal();
      await flushPromises();

      await pick(wrapper, CLIENT);
      await pick(wrapper, null);

      expect(shownBilling(wrapper)).toEqual({
        client_name: '', client_email: '', client_contact_name: '', client_identification: '',
      });
    });

    // Falla si enlazar un registro antiguo borra el nombre que traía escrito.
    it('keeps the free text of an old record that had no client', async () => {
      const wrapper = mountModal({ record: LEGACY_RECORD });
      await flushPromises();

      await pick(wrapper, CLIENT);

      expect(shownBilling(wrapper)).toEqual({
        ...SAVED_BILLING, client_name: 'Jimmy & Daniel - Mimittos', client_email: CLIENT.email,
      });
    });

    // Falla si «Crear nuevo» propone el nombre del cliente que se está reemplazando.
    it('starts a new client without the name of the previous one', async () => {
      const wrapper = mountModal({ record: LINKED_RECORD });
      await flushPromises();

      await pick(wrapper, null);
      wrapper.findComponent(ClientAutocompleteStub).vm.$emit('create-new', '');
      await flushPromises();

      expect(
        wrapper.get('[data-testid="hosting-form-inline-client-name"]').element.value,
      ).toBe('');
    });
  });

  describe('when the monthly value or the modality changes', () => {
    const SAVED = {
      ...LEGACY_RECORD, monthly_value: '50000.00', payment_per_cycle: '150000.00', vat_rate: '19.00',
    };

    async function edit(record = SAVED) {
      const wrapper = mountModal({ record });
      await flushPromises();
      return wrapper;
    }

    const payment = (wrapper) => wrapper.get('[data-testid="hosting-form-per-cycle"]');
    const notice = (wrapper) => wrapper.find('[data-testid="hosting-form-payment-notice"]');
    const changeMonthly = (wrapper, value) => (
      wrapper.get('[data-testid="hosting-form-monthly"]').setValue(value)
    );

    async function save(wrapper) {
      await wrapper.get('form').trigger('submit');
      return wrapper.emitted('submit')[0][0];
    }

    // Falla si el valor nuevo se guarda con el pago por ciclo del valor anterior.
    it('shows and saves the payment of the new monthly value', async () => {
      const wrapper = await edit();

      await changeMonthly(wrapper, '60000');

      expect(payment(wrapper).element.value).toBe('180000.00');
      expect(notice(wrapper).text()).toBe(
        'El pago pasa de $150.000 a $180.000. Si acordaste un descuento, corrígelo antes de guardar.',
      );
      const payload = await save(wrapper);
      expect(payload).toMatchObject({ monthly_value: '60000', payment_per_cycle: '180000.00' });
      expect(payload).not.toHaveProperty('amount');
    });

    // Falla si cambiar la modalidad conserva el pago de los meses anteriores.
    it.each([
      ['semiannual', '300000.00', 'a $300.000.'],
      ['nine_month', '450000.00', 'a $450.000.'],
    ])('shows and saves the payment of the %s modality', async (modality, total, told) => {
      const wrapper = await edit();

      wrapper.findComponent({ name: 'BaseSelect' }).vm.$emit('update:modelValue', modality);
      await flushPromises();

      expect(payment(wrapper).element.value).toBe(total);
      expect(notice(wrapper).text()).toContain(told);
      expect(await save(wrapper)).toMatchObject({ payment_modality: modality, payment_per_cycle: total });
    });

    // Falla si el formulario vuelve a escribir su cuenta sobre el pago que corrigió la persona.
    it('saves the payment corrected by hand', async () => {
      const wrapper = await edit();
      await changeMonthly(wrapper, '60000');
      await payment(wrapper).setValue('162000');

      await changeMonthly(wrapper, '65000');

      expect(payment(wrapper).element.value).toBe('162000.00');
      expect(notice(wrapper).text()).toContain(
        'El pago pasa de $150.000 a $162.000. Con el cambio serían $195.000.',
      );
      expect(await save(wrapper)).toMatchObject({
        monthly_value: '65000', amount: '162000', amount_mode: 'vat_included',
      });
    });

    // Falla si un pago ya escrito se reemplaza sin avisar, o si no se puede tomar el calculado.
    it('keeps a payment typed before the change until the calculated one is chosen', async () => {
      const wrapper = await edit();
      await payment(wrapper).setValue('140000');
      await changeMonthly(wrapper, '60000');
      const kept = payment(wrapper).element.value;
      const offered = notice(wrapper).text();

      await wrapper.get('[data-testid="hosting-form-use-suggested-payment"]').trigger('click');

      expect(kept).toBe('140000.00');
      expect(offered).toContain('El pago pasa de $150.000 a $140.000. Con el cambio serían $180.000.');
      expect(payment(wrapper).element.value).toBe('180000.00');
      const payload = await save(wrapper);
      expect(payload.payment_per_cycle).toBe('180000.00');
      expect(payload).not.toHaveProperty('amount');
    });

    // Falla si guardar otro dato borra un descuento ya acordado.
    it('leaves an agreed payment alone while the terms stay the same', async () => {
      const wrapper = await edit({ ...SAVED, payment_per_cycle: '135000.00' });

      await wrapper.get('[data-testid="hosting-form-benefit"]').setValue('Dominio incluido');

      expect(notice(wrapper).exists()).toBe(false);
      expect(await save(wrapper)).toMatchObject({
        benefit: 'Dominio incluido', payment_per_cycle: '135000.00',
      });
    });

    // Falla si volver al valor guardado deja en pantalla el pago calculado para el otro valor.
    it('brings the agreed payment back with the saved terms', async () => {
      const wrapper = await edit({ ...SAVED, payment_per_cycle: '135000.00' });
      await changeMonthly(wrapper, '60000');

      await changeMonthly(wrapper, '50000');

      expect(payment(wrapper).element.value).toBe('135000.00');
      expect(notice(wrapper).exists()).toBe(false);
    });

    // Falla si, mirando el valor antes de IVA, se guarda un total distinto del que está en pantalla.
    it('saves the total on screen when the amount is shown before VAT', async () => {
      const wrapper = await edit();
      await wrapper.findAll('[role="tab"]').find((tab) => tab.text() === 'Antes de IVA').trigger('click');

      await changeMonthly(wrapper, '60000');

      expect(payment(wrapper).element.value).toBe('151260.50');
      expect(wrapper.get('[data-testid="vat-total"]').text()).toBe('$180.000 COP');
      expect(await save(wrapper)).toMatchObject({ vat_rate: '19.00', payment_per_cycle: '180000.00' });
    });

    // Falla si dejar el pago vacío vuelve a guardar el valor nuevo con el pago viejo.
    it('saves the calculated payment when the field is left empty', async () => {
      const wrapper = await edit();
      await changeMonthly(wrapper, '60000');

      await payment(wrapper).setValue('');

      expect(notice(wrapper).text()).toContain(
        'Si lo dejas vacío, el pago pasa de $150.000 a $180.000.',
      );
      expect((await save(wrapper)).payment_per_cycle).toBe('180000.00');
    });

    async function editFromTheTable(monthlyValue) {
      const wrapper = mountModal({ open: false });
      await wrapper.setProps({ open: true, record: SAVED, monthlyValue });
      await flushPromises();
      return wrapper;
    }

    // Falla si un valor escrito en la tabla llega sin su pago, o guarda también la vigencia de esa fila,
    // que pudo quedar vieja mientras la lista estaba abierta.
    it('opens with the value typed in the table and saves only its terms', async () => {
      const wrapper = await editFromTheTable(60000);

      expect(payment(wrapper).element.value).toBe('180000.00');
      expect(notice(wrapper).text()).toContain('El pago pasa de $150.000 a $180.000.');
      expect(await save(wrapper)).toEqual({
        monthly_value: 60000, payment_modality: 'quarterly', payment_per_cycle: '180000.00',
      });
    });

    // Falla si lo que se edita en ese mismo formulario se pierde al guardar.
    it('also saves what is edited after opening from the table', async () => {
      const wrapper = await editFromTheTable(60000);
      await wrapper.get('[data-testid="hosting-form-benefit"]').setValue('Dominio incluido');

      await payment(wrapper).setValue('162000');

      expect(await save(wrapper)).toEqual({
        monthly_value: 60000, payment_modality: 'quarterly',
        amount: '162000', amount_mode: 'vat_included', benefit: 'Dominio incluido',
      });
    });

    // Falla si el pago escrito para un hosting aparece al abrir el siguiente.
    it('starts clean with the next record', async () => {
      const wrapper = await edit();
      await payment(wrapper).setValue('140000');
      await changeMonthly(wrapper, '60000');

      await wrapper.setProps({ record: { ...SAVED, id: 2, payment_per_cycle: '135000.00' } });
      await flushPromises();

      expect(payment(wrapper).element.value).toBe('135000.00');
      expect(notice(wrapper).exists()).toBe(false);
      expect((await save(wrapper)).payment_per_cycle).toBe('135000.00');
    });
  });

  it('suggests the matching client when editing a legacy record', async () => {
    const wrapper = mountModal({ record: { ...LEGACY_RECORD } });
    await flushPromises();

    const suggestion = wrapper.find('[data-testid="hosting-form-client-suggestion"]');
    expect(suggestion.text()).toContain('MIMITTOS');
    expect(get_request).toHaveBeenCalledWith(
      expect.stringContaining('client-profiles/search/'),
      expect.anything(),
    );

    await wrapper.find('[data-testid="hosting-form-accept-suggestion"]').trigger('click');
    await wrapper.find('form').trigger('submit');

    expect(wrapper.emitted('submit')[0][0].client).toBe(5);
  });

  it('flags a legacy record as pending instead of blocking it', async () => {
    const wrapper = mountModal({ record: { ...LEGACY_RECORD } });
    await flushPromises();

    expect(wrapper.find('[data-testid="hosting-form-client-pending"]').exists()).toBe(true);

    // Saving without a client still works: completing it is a separate step.
    await wrapper.find('form').trigger('submit');
    expect(wrapper.emitted('submit')[0][0].client).toBeNull();
  });

  it('offers no suggestion when nothing resembles a registered client', async () => {
    get_request.mockResolvedValue({ data: [] });
    const wrapper = mountModal({
      record: { ...LEGACY_RECORD, client_name: 'Katerin Ruiz - Senses Candles' },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="hosting-form-client-suggestion"]').exists()).toBe(false);
  });

  it('creates a client inline and links it', async () => {
    const wrapper = mountModal();
    await flushPromises();

    wrapper.findComponent(ClientAutocompleteStub).vm.$emit('create-new', 'Senses Candles');
    await flushPromises();
    expect(
      wrapper.find('[data-testid="hosting-form-inline-client-name"]').element.value,
    ).toBe('Senses Candles');

    create_request.mockResolvedValueOnce({
      data: { ...CLIENT, id: 12, name: 'Senses Candles', company: '' },
    });
    await wrapper.find('[data-testid="hosting-form-inline-client-save"]').trigger('click');
    await flushPromises();

    expect(create_request).toHaveBeenCalledWith(
      'proposals/client-profiles/create/',
      expect.objectContaining({ name: 'Senses Candles' }),
    );
    expect(wrapper.find('[data-testid="hosting-form-inline-client"]').exists()).toBe(false);

    await wrapper.find('[data-testid="hosting-form-monthly"]').setValue('38333');
    await wrapper.find('form').trigger('submit');
    expect(wrapper.emitted('submit')[0][0].client).toBe(12);
  });

  // Falla si el alta rápida intenta enviar un cliente sin nombre o no explica el campo incompleto.
  it('rejects an empty inline hosting client name', async () => {
    const wrapper = mountModal();
    await flushPromises();
    wrapper.findComponent(ClientAutocompleteStub).vm.$emit('create-new', '');
    await flushPromises();

    await wrapper.get('[data-testid="hosting-form-inline-client-save"]').trigger('click');

    expect(create_request).toHaveBeenCalledTimes(0);
    expectDescribedError(wrapper, 'hosting-form-inline-client-name', 'Escribe el nombre del cliente.');
  });

  // Falla si el rechazo de correo del servidor se vuelve un aviso general en lugar de marcar su control.
  it('places inline hosting email rejection on its control', async () => {
    const wrapper = mountModal();
    jest.spyOn(useProposalClientsStore(), 'createClient').mockResolvedValue({
      success: false,
      errors: { email: ['Ese correo ya existe.'] },
    });
    await flushPromises();
    wrapper.findComponent(ClientAutocompleteStub).vm.$emit('create-new', 'Senses Candles');
    await flushPromises();

    await wrapper.get('[data-testid="hosting-form-inline-client-save"]').trigger('click');
    await flushPromises();

    const emailControl = wrapper.get('[data-testid="hosting-form-inline-client-email"]');
    const emailError = wrapper.get(`#${emailControl.attributes('aria-describedby')}`);
    expect(emailControl.attributes('aria-invalid')).toBe('true');
    expect(emailError.attributes('role')).toBe('alert');
    expect(emailError.text()).toBe('Ese correo ya existe.');
  });

  it('pre-fills the only project on create but never on edit (PA-51)', async () => {
    const creating = mountModal();
    await flushPromises();
    expect(
      creating.findComponent({ name: 'ProjectSelect' }).props('autoSelectSingle'),
    ).toBe(true);

    const editing = mountModal({ record: LEGACY_RECORD });
    await flushPromises();
    expect(
      editing.findComponent({ name: 'ProjectSelect' }).props('autoSelectSingle'),
    ).toBe(false);
  });
});
