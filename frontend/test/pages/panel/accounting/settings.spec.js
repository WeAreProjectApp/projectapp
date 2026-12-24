import { flushPromises, mount } from '@vue/test-utils';
import { reactive } from 'vue';

const mockStore = reactive({
  settings: null,
  isLoading: false,
  isUpdating: false,
  error: null,
  fetchSettings: jest.fn(),
  updateSettings: jest.fn(),
});

jest.mock('~/stores/accounting', () => ({ useAccountingStore: () => mockStore }));
jest.mock('~/stores/services/request_http', () => ({ create_request: jest.fn() }));
jest.mock('~/composables/usePanelNotify', () => ({
  usePanelNotify: () => ({ success: jest.fn(), error: jest.fn() }),
}));
jest.mock('~/composables/usePanelRefresh', () => ({ usePanelRefresh: jest.fn() }));
jest.mock('vue-router', () => ({ onBeforeRouteLeave: jest.fn() }));

import AccountingErrorState from '~/components/accounting/AccountingErrorState.vue';
import UnsavedChangesNotice from '~/components/panel/UnsavedChangesNotice.vue';
import SettingsPage from '~/pages/panel/accounting/settings.vue';

const SAVED = {
  notifications_enabled: false,
  card_reminder_enabled: false,
  statement_reminder_enabled: true,
  hosting_expiry_reminder_enabled: false,
  payment_calendar_enabled: true,
  overdue_reminder_frequency: 'weekly',
  usd_exchange_rate: '4100.00',
  income_default_view_mode: 'classic',
  collection_accounts_view_mode: 'classic',
  collection_accounts_group_by: 'project',
};

function mountPage() {
  return mount(SettingsPage, {
    shallow: true,
    global: {
      stubs: {
        BasePageShell: { template: '<div><slot /></div>' },
        BaseButton: {
          emits: ['click'],
          template: '<button v-bind="$attrs" type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BaseToggle: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<button type="button" :aria-checked="String(modelValue)" @click="$emit(\'update:modelValue\', !modelValue)" />',
        },
        NuxtLink: true,
      },
    },
  });
}

describe('accounting settings page', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockStore.settings = null;
    mockStore.error = null;
    global.definePageMeta = jest.fn();
    global.useLocalePath = () => (path) => path;
  });

  afterEach(() => {
    delete global.useLocalePath;
  });

  // Fails if the page shows, and saves, the values its form is born with instead
  // of the configuration another view already loaded, when reading it again fails.
  it('saves the configuration in memory when it cannot be read again', async () => {
    mockStore.settings = { ...SAVED };
    mockStore.fetchSettings.mockImplementation(async () => {
      mockStore.error = 'settings_failed';
      return { success: false, message: 'Sin conexión' };
    });
    mockStore.updateSettings.mockResolvedValue({ success: true, data: { ...SAVED } });
    const wrapper = mountPage();
    await flushPromises();

    await wrapper.get('[data-testid="settings-save-button"]').trigger('click');
    await flushPromises();

    expect(mockStore.updateSettings).toHaveBeenCalledWith({ ...SAVED, usd_exchange_rate: 4100 });
    wrapper.unmount();
  });

  // Fails if another accounting request that fails too hides the error, and leaves the
  // values the form is born with ready to be saved.
  it('keeps the error and offers no form when the configuration was never read', async () => {
    mockStore.fetchSettings.mockImplementation(async () => {
      mockStore.error = 'settings_failed';
      return { success: false, message: 'Sin conexión' };
    });
    const wrapper = mountPage();
    await flushPromises();

    mockStore.error = 'fetch_failed';
    await flushPromises();

    expect(wrapper.getComponent(AccountingErrorState).props('title')).toBe('No se pudo cargar la configuración');
    expect(wrapper.find('[data-testid="settings-save-button"]').exists()).toBe(false);
    wrapper.unmount();
  });

  // Fails if the answer of a save puts back the switch that was moved while it was on its way.
  it('keeps as not saved what is changed while a save is answering', async () => {
    mockStore.fetchSettings.mockImplementation(async () => {
      mockStore.settings = { ...SAVED };
      return { success: true, data: { ...SAVED } };
    });
    let answer;
    mockStore.updateSettings.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    const wrapper = mountPage();
    await flushPromises();
    const cardReminder = () => wrapper.get('[data-testid="settings-card-reminder-toggle"]');

    await wrapper.get('[data-testid="settings-save-button"]').trigger('click');
    await cardReminder().trigger('click');
    answer({ success: true, data: { ...SAVED, usd_exchange_rate: '4200.00' } });
    await flushPromises();

    expect(cardReminder().attributes('aria-checked')).toBe('true');
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('Recordatorio de tarjetas sin guardar');
    wrapper.unmount();
  });
});
