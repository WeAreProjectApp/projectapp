/**
 * Edit page of a diagnostic, with the real store: only the server is simulated.
 */
import { TextEncoder } from 'util';
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

jest.mock('~/stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  put_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}));
jest.mock('vue-router', () => ({ onBeforeRouteLeave: jest.fn() }));

import UnsavedChangesNotice from '~/components/panel/UnsavedChangesNotice.vue';
import ClientAutocomplete from '~/components/ui/ClientAutocomplete.vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import EditPage from '~/pages/panel/diagnostics/[id]/edit.vue';
import { usePanelRefreshStore } from '~/stores/panel_refresh';
import { create_request, get_request, patch_request } from '~/stores/services/request_http';

const AURORA = { id: 701, name: 'Tienda Aurora', email: 'aurora@example.com', phone: '', company: '', is_email_placeholder: false };
const BRISA = { id: 702, name: 'Clínica Brisa', email: 'brisa@example.com', phone: '', company: '', is_email_placeholder: false };

/** A diagnostic that was not sent yet, so the server makes its link again when the client changes. */
const DRAFT = {
  id: 55,
  title: 'Diagnóstico de Aurora',
  status: 'draft',
  language: 'es',
  slug: 'tienda-aurora',
  client: AURORA,
  client_name: AURORA.name,
  client_email: AURORA.email,
  client_phone: '',
  client_company: '',
  investment_amount: '5000000.00',
  currency: 'COP',
  payment_terms: { initial_pct: 60, final_pct: 40 },
  duration_label: '1 semana',
  expires_at: null,
  view_count: 0,
  sections: [{
    id: 9, section_type: 'purpose', title: 'Propósito', order: 1, is_enabled: true, visibility: 'both', content_json: {},
  }],
};

async function openDiagnostic() {
  get_request.mockResolvedValueOnce({ data: DRAFT });
  const wrapper = mount(EditPage, {
    global: {
      stubs: {
        NuxtLink: { template: '<a><slot /></a>' },
        BaseFormField: { template: '<div><slot /></div>' },
        BaseInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)">',
        },
        BaseTabs: {
          props: ['tabs', 'modelValue'],
          emits: ['update:modelValue'],
          template: '<div><button v-for="tab in tabs" :key="tab.id" type="button" role="tab" @click="$emit(\'update:modelValue\', tab.id)">{{ tab.label }}</button></div>',
        },
        BaseCheckbox: true,
        BaseChoiceSelect: true,
        BaseModal: true,
        ClientAutocomplete: true,
        ConfirmModal: true,
        DiagnosticActionsModal: true,
        DiagnosticExpirationChip: true,
        DiagnosticStatusBadge: true,
        UnsavedChangesNotice: true,
      },
    },
  });
  await flushPromises();
  return wrapper;
}

const addressOf = (wrapper) => wrapper.get('[data-testid="diagnostic-slug-input"]');
const titleOf = (wrapper) => wrapper.get('[data-testid="diagnostic-edit-title"]');
const amountOf = (wrapper) => wrapper.get('[data-testid="diagnostic-edit-investment"]');
const phoneOf = (wrapper) => wrapper.get('[data-testid="diagnostic-edit-client-phone"]');
const press = (wrapper, selector, label) => (
  wrapper.findAll(selector).find((control) => control.text() === label).trigger('click')
);

/** Paste a JSON in its tab and apply it: the general data go first, and then the sections. */
async function applyJson(wrapper, json) {
  await press(wrapper, '[role="tab"]', 'JSON');
  await wrapper.get('textarea:not([readonly])').setValue(JSON.stringify(json));
  await press(wrapper, 'button', 'Aplicar JSON');
  await flushPromises();
}

/** Pick another client and save the general data, which do not carry the address. */
async function handTo(wrapper, client) {
  const picker = wrapper.getComponent(ClientAutocomplete);
  picker.vm.$emit('update:modelValue', client.id);
  picker.vm.$emit('select', client);
  await wrapper.get('form').trigger('submit');
  await flushPromises();
}

describe('diagnostic edit page', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    setActivePinia(createPinia());
    global.definePageMeta = jest.fn();
    global.useLocalePath = () => (path) => path;
    global.useRoute = () => ({ params: { id: '55' }, query: {} });
    global.useRouter = () => ({ push: jest.fn(), replace: jest.fn() });
    // The JSON tab says how much its text weighs, and jsdom brings no encoder.
    global.TextEncoder = TextEncoder;
  });

  afterEach(() => {
    usePanelNotify().clearAll();
    delete global.TextEncoder;
    delete global.definePageMeta;
    delete global.useLocalePath;
    delete global.useRoute;
    delete global.useRouter;
  });

  // Fails if the link the server makes for the new client replaces the address that was being written.
  it('keeps the address typed and not saved when another client is saved', async () => {
    patch_request.mockResolvedValueOnce({
      data: { ...DRAFT, client: BRISA, client_name: BRISA.name, client_email: BRISA.email, slug: 'clinica-brisa' },
    });
    const wrapper = await openDiagnostic();
    await addressOf(wrapper).setValue('revision-especial');

    await handTo(wrapper, BRISA);

    expect(patch_request).toHaveBeenCalledWith('diagnostics/55/update/', expect.objectContaining({ client_id: 702 }));
    expect(addressOf(wrapper).element.value).toBe('revision-especial');
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('URL personalizada sin guardar');
    wrapper.unmount();
  });

  // Fails if, with nothing typed, the field stays with the link that names the previous client.
  it('shows the link made for the new client when nobody was writing another', async () => {
    patch_request.mockResolvedValueOnce({
      data: { ...DRAFT, client: BRISA, client_name: BRISA.name, client_email: BRISA.email, slug: 'clinica-brisa' },
    });
    const wrapper = await openDiagnostic();
    expect(addressOf(wrapper).element.value).toBe('tienda-aurora');

    await handTo(wrapper, BRISA);

    expect(addressOf(wrapper).element.value).toBe('clinica-brisa');
    expect(wrapper.findComponent(UnsavedChangesNotice).exists()).toBe(false);
    wrapper.unmount();
  });

  // Fails if what «Regenerar» wrote stays, and one click gives the new client a link with the name of the previous one.
  it('shows the link made for the new client over the one that «Regenerar» wrote and nobody saved', async () => {
    patch_request.mockResolvedValueOnce({
      data: { ...DRAFT, client: BRISA, client_name: BRISA.name, client_email: BRISA.email, slug: 'clinica-brisa' },
    });
    const wrapper = await openDiagnostic();
    await press(wrapper, 'button', 'Regenerar');
    expect(addressOf(wrapper).element.value).toMatch(/^tienda-aurora-[a-z]{8}$/);
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('URL personalizada sin guardar');

    await handTo(wrapper, BRISA);

    expect(addressOf(wrapper).element.value).toBe('clinica-brisa');
    expect(wrapper.findComponent(UnsavedChangesNotice).exists()).toBe(false);
    wrapper.unmount();
  });

  // Fails if General keeps the previous values when the sections of a JSON are refused:
  // whoever corrects the title there sends them back over what the JSON stored.
  it('shows and saves in General what a JSON stored before its sections were refused', async () => {
    const wrapper = await openDiagnostic();
    patch_request.mockResolvedValue({ data: { ...DRAFT, investment_amount: '9000000.00' } });
    create_request.mockRejectedValueOnce({ response: { status: 400, data: { error: 'falta el título' } } });

    await press(wrapper, '[role="tab"]', 'JSON');
    await wrapper.get('textarea:not([readonly])').setValue(
      JSON.stringify({ metadata: { investment_amount: '9000000.00' }, sections: DRAFT.sections }),
    );
    await press(wrapper, 'button', 'Aplicar JSON');
    await flushPromises();
    expect(wrapper.text()).toContain('Se aplicaron los datos generales, pero fallaron las secciones: falta el título.');
    await press(wrapper, '[role="tab"]', 'General');

    expect(amountOf(wrapper).element.value).toBe('9000000.00');
    await titleOf(wrapper).setValue('Diagnóstico corregido');
    await wrapper.get('form').trigger('submit');
    await flushPromises();
    expect(patch_request).toHaveBeenLastCalledWith(
      'diagnostics/55/update/',
      expect.objectContaining({ title: 'Diagnóstico corregido', investment_amount: '9000000.00' }),
    );
    wrapper.unmount();
  });

  // Fails if a JSON goes over what was typed in General, before it or while its sections are answered.
  it.each([
    { json: 'whole', metadata: { investment_amount: '9000000.00' }, end: 'stored', amount: '9000000.00' },
    { json: 'whole', metadata: { investment_amount: '9000000.00' }, end: 'refused', amount: '9000000.00' },
    { json: 'that only brings sections', metadata: {}, end: 'stored', amount: '5000000.00' },
  ])('keeps what was typed in General when the sections of a JSON $json are $end', async ({ metadata, end, amount }) => {
    let answer;
    patch_request.mockResolvedValueOnce({ data: { ...DRAFT, investment_amount: '9000000.00' } });
    create_request.mockReturnValueOnce(new Promise((resolve, reject) => {
      answer = {
        stored: () => resolve({ data: { ...DRAFT, investment_amount: amount } }),
        refused: () => reject({ response: { status: 400, data: { error: 'falta el título' } } }),
      }[end];
    }));
    const wrapper = await openDiagnostic();
    await phoneOf(wrapper).setValue('+57 300 000 0001');
    await applyJson(wrapper, { metadata, sections: DRAFT.sections });
    await press(wrapper, '[role="tab"]', 'General');
    await titleOf(wrapper).setValue('Diagnóstico corregido');

    answer();
    await flushPromises();

    expect(titleOf(wrapper).element.value).toBe('Diagnóstico corregido');
    expect(phoneOf(wrapper).element.value).toBe('+57 300 000 0001');
    expect(amountOf(wrapper).element.value).toBe(amount);
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('Título y teléfono del cliente sin guardar');
    wrapper.unmount();
  });

  // Fails if the phone typed for one client ends up in the diagnostic of the one that the JSON brings.
  it('leaves behind the contact data typed for a client that a JSON replaces', async () => {
    const handed = { ...DRAFT, client: BRISA, client_name: BRISA.name, client_email: BRISA.email, slug: 'clinica-brisa' };
    patch_request.mockResolvedValueOnce({ data: handed });
    create_request.mockResolvedValueOnce({ data: handed });
    const wrapper = await openDiagnostic();
    await phoneOf(wrapper).setValue('+57 300 000 0001');
    await titleOf(wrapper).setValue('Diagnóstico corregido');

    await applyJson(wrapper, { metadata: { client: { id: BRISA.id } }, sections: DRAFT.sections });
    await press(wrapper, '[role="tab"]', 'General');

    expect(phoneOf(wrapper).element.value).toBe('');
    expect(titleOf(wrapper).element.value).toBe('Diagnóstico corregido');
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('Título sin guardar');
    wrapper.unmount();
  });

  // Fails if the client picked by hand gets data of the one that a JSON brings.
  it('keeps whole the client picked by hand when a JSON brings another', async () => {
    const handed = {
      ...DRAFT, client: BRISA, client_name: BRISA.name, client_email: BRISA.email, client_company: 'Brisa SAS',
    };
    patch_request.mockResolvedValueOnce({ data: handed });
    create_request.mockResolvedValueOnce({ data: handed });
    const wrapper = await openDiagnostic();
    const picked = { ...AURORA, id: 703, name: 'Café Cumbre', email: 'cumbre@example.com' };
    wrapper.getComponent(ClientAutocomplete).vm.$emit('select', picked);

    await applyJson(wrapper, { metadata: { client: { id: BRISA.id } }, sections: DRAFT.sections });
    await press(wrapper, '[role="tab"]', 'General');

    expect(wrapper.getComponent(ClientAutocomplete).props('modelValue')).toBe(703);
    expect(wrapper.get('[data-testid="diagnostic-edit-client-name"]').element.value).toBe('Café Cumbre');
    expect(wrapper.get('[data-testid="diagnostic-edit-client-company"]').element.value).toBe('');
    wrapper.unmount();
  });

  // Fails if a refresh that could not read anything passes for a good one.
  it('keeps what it had, and says so, when a refresh fails', async () => {
    const wrapper = await openDiagnostic();
    get_request.mockRejectedValueOnce({ response: { status: 500, data: null } });

    await usePanelRefreshStore().trigger();
    await flushPromises();

    expect(usePanelNotify().notifications.value).toEqual([
      expect.objectContaining({
        type: 'error', title: 'No se pudo volver a leer el diagnóstico', detail: 'La pantalla no cambió.',
      }),
    ]);
    expect(titleOf(wrapper).element.value).toBe('Diagnóstico de Aurora');
    wrapper.unmount();
  });

  // Fails if a refresh that fails after leaving the page says, over the next one, that it did not change.
  it('says nothing about a refresh that fails after leaving the page', async () => {
    const wrapper = await openDiagnostic();
    let fail;
    get_request.mockReturnValueOnce(new Promise((_resolve, reject) => {
      fail = () => reject(new Error('Network Error'));
    }));
    const refresh = usePanelRefreshStore().trigger();
    wrapper.unmount();

    fail();
    await refresh;
    await flushPromises();

    expect(get_request).toHaveBeenCalledTimes(2);
    expect(usePanelNotify().notifications.value).toEqual([]);
  });
});
