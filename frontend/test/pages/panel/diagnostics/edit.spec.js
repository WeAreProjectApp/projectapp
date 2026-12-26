/**
 * Edit page of a diagnostic, with the real store: only the server is simulated.
 */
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
import { get_request, patch_request } from '~/stores/services/request_http';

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
  sections: [],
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
        BaseCheckbox: true,
        BaseChoiceSelect: true,
        BaseModal: true,
        BaseTabs: true,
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
  });

  afterEach(() => {
    usePanelNotify().clearAll();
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
});
