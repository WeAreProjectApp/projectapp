import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { nextTick, reactive } from 'vue';
import BaseInput from '~/components/base/BaseInput.vue';
import BaseSelect from '~/components/base/BaseSelect.vue';
import ProposalGeneralTab from '~/components/panel/proposal/ProposalGeneralTab.vue';

const ConfirmModalStub = {
  props: ['modelValue', 'title', 'message', 'confirmText', 'cancelText', 'variant'],
  emits: ['update:modelValue', 'confirm', 'cancel'],
  template: `
    <div v-if="modelValue" data-testid="confirm-stub">
      <p>{{ message }}</p>
      <button type="button" data-testid="confirm-no" @click="$emit('cancel')">{{ cancelText }}</button>
      <button type="button" data-testid="confirm-yes" @click="$emit('confirm')">{{ confirmText }}</button>
    </div>
  `,
};

function createForm(overrides = {}) {
  return reactive({
    title: 'Propuesta de regresión',
    project_type: '',
    market_type: '',
    language: 'es',
    expires_at: '',
    reminder_days: 3,
    urgency_reminder_days: 15,
    discount_percent: 0,
    ...overrides,
  });
}

function mountGeneral(form) {
  return mount(ProposalGeneralTab, {
    props: {
      proposal: { id: 226, title: form.title, status: 'draft', slug: '', sections: [] },
      form,
    },
    global: {
      plugins: [createPinia()],
      components: { BaseInput, BaseSelect },
      mocks: { $t: (key) => key },
      stubs: {
        TabSplitLayout: { template: '<div><slot name="main" /></div>' },
        BaseTooltip: true,
        ClientAutocomplete: true,
      },
    },
  });
}

describe('ProposalGeneralTab expiry', () => {
  let wrapper;

  beforeEach(() => {
    jest.useFakeTimers();
    jest.setSystemTime(new Date(2026, 10, 6, 10, 0));
  });

  afterEach(() => {
    wrapper?.unmount();
    jest.useRealTimers();
  });

  // PA-226: the tab mounts before the page hydrates its shared form.
  it.each([
    ['expired', '2026-10-15T14:30', '1'],
    ['future', '2026-11-20T14:30', '14'],
    ['late future', '2026-11-20T23:30', '14'],
    ['empty', '', '21'],
  ])('preserves the saved %s expiry during hydration', async (_label, savedDate, days) => {
    const form = createForm();
    wrapper = mountGeneral(form);

    form.expires_at = savedDate;
    await nextTick();

    expect(wrapper.get('[data-testid="proposal-expiry-date"]').element.value).toBe(savedDate);
    expect(wrapper.get('[data-testid="proposal-expiry-days"]').element.value).toBe(days);
    expect(form.expires_at).toBe(savedDate);
  });

  it('preserves the refreshed expiry on a mounted tab', async () => {
    const form = createForm({ expires_at: '2026-11-20T14:30' });
    wrapper = mountGeneral(form);

    form.expires_at = '2026-10-15T14:30';
    await nextTick();

    expect(wrapper.get('[data-testid="proposal-expiry-days"]').element.value).toBe('1');
    expect(form.expires_at).toBe('2026-10-15T14:30');
  });

  it('preserves a date typed near midnight', async () => {
    const form = createForm({ expires_at: '2026-11-20T14:30' });
    wrapper = mountGeneral(form);

    await wrapper.get('[data-testid="proposal-expiry-date"]').setValue('2026-11-20T23:30');

    expect(wrapper.get('[data-testid="proposal-expiry-days"]').element.value).toBe('14');
    expect(form.expires_at).toBe('2026-11-20T23:30');
  });

  it('updates the expiry after editing the days', async () => {
    const form = createForm({ expires_at: '2026-10-15T14:30' });
    wrapper = mountGeneral(form);

    await wrapper.get('[data-testid="proposal-expiry-days"]').setValue('7');

    expect(wrapper.get('[data-testid="proposal-expiry-date"]').element.value).toBe('2026-11-13T14:30');
    expect(form.expires_at).toBe('2026-11-13T14:30');
  });

  it('uses the current time when adding days to an empty expiry', async () => {
    const form = createForm();
    wrapper = mountGeneral(form);

    await wrapper.get('[data-testid="proposal-expiry-days"]').setValue('7');

    expect(form.expires_at).toBe('2026-11-13T10:00');
  });

  it('keeps a cleared expiry empty', async () => {
    const form = createForm({ expires_at: '2026-11-20T14:30' });
    wrapper = mountGeneral(form);

    await wrapper.get('[data-testid="proposal-expiry-date"]').setValue('');

    expect(wrapper.get('[data-testid="proposal-expiry-days"]').element.value).toBe('21');
    expect(form.expires_at).toBe('');
  });
});

describe('ProposalGeneralTab registered client details', () => {
  const stored = { id: 17, name: 'Cliente A', email: 'a@example.com', phone: '+573001234567', company: 'Empresa A' };

  function mountClient(proposalOverrides = {}, stubs = {}) {
    const form = createForm({ client_email: 'snapshot@example.com' });
    return mount(ProposalGeneralTab, {
      props: {
        proposal: { id: 226, title: form.title, status: 'draft', client: stored, ...proposalOverrides },
        form,
      },
      global: {
        plugins: [createPinia()],
        components: { BaseInput, BaseSelect },
        mocks: { $t: (key) => key },
        stubs: {
          TabSplitLayout: { template: '<div><slot name="main" /></div>' },
          BaseTooltip: true,
          ClientAutocomplete: true,
          ...stubs,
        },
      },
    });
  }

  it('shows the selected profile and handles a missing registered email', async () => {
    const wrapper = mountClient();
    const contact = wrapper.get('[data-testid="proposal-general-client"]');
    expect(contact.get('[data-testid="proposal-general-client-email"]').text()).toBe('a@example.com');
    expect(contact.text()).not.toContain('snapshot@example.com');

    const next = { id: 18, name: 'Cliente B', email: 'temp@example.com', is_email_placeholder: true };
    wrapper.getComponent({ name: 'ClientAutocomplete' }).vm.$emit('select', next);
    expect(wrapper.emitted('client-selected')).toEqual([[next]]);
    await wrapper.setProps({ selectedClient: next });
    expect(contact.get('[data-testid="proposal-general-client-name"]').text()).toBe('Cliente B');
    expect(contact.get('[data-testid="proposal-general-client-email"]').text())
      .toBe('panelUsability.proposalClient.emailMissing');
    expect(contact.text()).not.toContain(stored.phone);
    expect(contact.text()).not.toContain(stored.company);
    wrapper.unmount();
  });

  it('shows the linked project client in read-only mode', () => {
    const wrapper = mountClient({ linked_project: { id: 32 } });
    expect(wrapper.get('[data-testid="proposal-general-client-email"]').text()).toBe('a@example.com');
    expect(wrapper.get('[data-testid="proposal-general-client-locked"]').exists()).toBe(true);
    expect(wrapper.findComponent({ name: 'ClientAutocomplete' }).exists()).toBe(false);
    wrapper.unmount();
  });

  // Falla si se guarda otro cliente sin saber antes que el contrato pierde a quien firma.
  it('says what another client does to the contract, and only then', async () => {
    const wrapper = mountClient({ contract_signer_on_client_change: 'ask_again' });
    const notice = '[data-testid="proposal-general-contract-signer-notice"]';
    expect(wrapper.find(notice).exists()).toBe(false);

    await wrapper.setProps({ selectedClient: { id: 18, name: 'Cliente B', email: 'b@example.com' } });

    expect(wrapper.get(notice).text()).toContain('Se van a pedir de nuevo los datos del contrato');
    wrapper.unmount();
  });

  // Fails if the team shares a link that the client cannot open, or if a client loses a readable one.
  it.each([
    ['a draft that was never sent', { status: 'draft', sent_at: null }, '4f1c2a9e-0000-4000-8000-000000000226'],
    ['a draft that expired unsent', { status: 'expired', sent_at: null }, '4f1c2a9e-0000-4000-8000-000000000226'],
    ['an expired proposal a client opened', { status: 'expired', sent_at: null, view_count: 1 }, 'cliente-a'],
    ['a sent proposal', { status: 'sent', sent_at: '2026-12-01T15:00:00Z' }, 'cliente-a'],
    ['a sent proposal moved back to draft', { status: 'draft', sent_at: '2026-12-01T15:00:00Z' }, 'cliente-a'],
    ['a sent proposal that expired', { status: 'expired', sent_at: '2026-12-01T15:00:00Z' }, 'cliente-a'],
  ])('offers the public link of %s', (_label, state, identifier) => {
    // The links live in the side column, which the shared stub leaves out.
    const wrapper = mountClient({
      uuid: '4f1c2a9e-0000-4000-8000-000000000226', slug: 'cliente-a', ...state,
    }, {
      TabSplitLayout: { template: '<div><slot name="aside" /></div>' },
      PanelDownloadLink: true,
      ProposalExplainerToggle: true,
    });

    const links = wrapper.findAll('a[href^="/proposal/"]').map((link) => link.attributes('href').split('?')[0]);

    expect(new Set(links)).toEqual(new Set([`/proposal/${identifier}`]));
    wrapper.unmount();
  });

  // Fails if «Regenerar» writes the name alone, or offers again the letters of the link it replaces.
  it('regenerates the link with the client name and other letters', async () => {
    const wrapper = mountClient({ client_name: 'Ana Vega', slug: 'ana-vega-kdtrmwbz' }, {
      TabSplitLayout: { template: '<div><slot name="aside" /></div>' },
      PanelDownloadLink: true,
      ProposalExplainerToggle: true,
    });

    await wrapper.findAll('button').find((button) => button.text() === 'Regenerar').trigger('click');

    const link = wrapper.get('[data-testid="proposal-slug-input"]').element.value;
    expect(link).toMatch(/^ana-vega-[bcdfghjkmnpqrstvwxz]{8}$/);
    expect(link).not.toBe('ana-vega-kdtrmwbz');
    wrapper.unmount();
  });

  // Fails if «Regenerar» replaces a link the client has without saying it stops opening, or does it after a «no».
  it.each([
    ['was sent', { status: 'sent', sent_at: '2026-12-01T15:00:00Z' }],
    ['was opened', { status: 'expired', sent_at: null, view_count: 1 }],
    ['was taken out of draft by hand', { status: 'negotiating', sent_at: null }],
  ])('asks before regenerating the link of a proposal that %s', async (_label, state) => {
    const wrapper = mountClient({ client_name: 'Ana Vega', slug: 'ana-vega-kdtrmwbz', ...state }, {
      TabSplitLayout: { template: '<div><slot name="aside" /></div>' },
      PanelDownloadLink: true,
      ProposalExplainerToggle: true,
      ConfirmModal: ConfirmModalStub,
    });
    const regenerate = () => wrapper.findAll('button').find((button) => button.text() === 'Regenerar').trigger('click');
    const link = wrapper.get('[data-testid="proposal-slug-input"]').element;

    await regenerate();
    expect(wrapper.get('[data-testid="confirm-stub"] p').text())
      .toBe('Esta propuesta ya se envió. Si cambias la dirección, el enlace que tiene el cliente deja de abrir.');
    await wrapper.get('[data-testid="confirm-no"]').trigger('click');
    await flushPromises();
    expect(link.value).toBe('ana-vega-kdtrmwbz');

    await regenerate();
    await wrapper.get('[data-testid="confirm-yes"]').trigger('click');
    await flushPromises();
    expect(link.value).toMatch(/^ana-vega-[bcdfghjkmnpqrstvwxz]{8}$/);
    expect(link.value).not.toBe('ana-vega-kdtrmwbz');
    wrapper.unmount();
  });

  describe('when another client is saved', () => {
    const address = (wrapper) => wrapper.get('[data-testid="proposal-slug-input"]').element;
    const button = (wrapper, text) => wrapper.findAll('button').find((candidate) => candidate.text() === text);

    function mountDraft() {
      return mountClient({ client_name: 'Ana Vega', slug: 'ana-vega-kdtrmwbz' }, {
        TabSplitLayout: { template: '<div><slot name="aside" /></div>' },
        PanelDownloadLink: true,
        ProposalExplainerToggle: true,
      });
    }

    // The page passes the proposal as the server answers it: nobody had the link, so it was made again.
    function saveAnotherClient(wrapper) {
      return wrapper.setProps({
        proposal: {
          ...wrapper.props('proposal'), client: { id: 18, name: 'Luis Mora' }, client_name: 'Luis Mora', slug: 'luis-mora-bcdfghjk',
        },
      });
    }

    // Fails if the link made for the new client replaces the address that was being written.
    it('keeps the address typed and not saved', async () => {
      const wrapper = mountDraft();
      await wrapper.get('[data-testid="proposal-slug-input"]').setValue('lanzamiento-de-marzo');

      await saveAnotherClient(wrapper);

      expect(address(wrapper).value).toBe('lanzamiento-de-marzo');
      expect(button(wrapper, 'Guardar').element.disabled).toBe(false);
      wrapper.unmount();
    });

    // Fails if, with nothing typed, the field stays with the link that names the previous client.
    it('shows the new link when nobody was writing another', async () => {
      const wrapper = mountDraft();

      await saveAnotherClient(wrapper);

      expect(address(wrapper).value).toBe('luis-mora-bcdfghjk');
      expect(button(wrapper, 'Guardar').element.disabled).toBe(true);
      wrapper.unmount();
    });

    // Fails if what «Regenerar» wrote stays, and one click gives the new client a link with the name of the previous one.
    it('shows the new link over the one that «Regenerar» wrote and nobody saved', async () => {
      const wrapper = mountDraft();
      await button(wrapper, 'Regenerar').trigger('click');
      expect(address(wrapper).value).not.toBe('ana-vega-kdtrmwbz');

      await saveAnotherClient(wrapper);

      expect(address(wrapper).value).toBe('luis-mora-bcdfghjk');
      expect(button(wrapper, 'Guardar').element.disabled).toBe(true);
      wrapper.unmount();
    });
  });
});
