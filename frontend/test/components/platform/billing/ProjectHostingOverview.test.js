/**
 * ProjectHostingOverview: the reconciled evidence shows each reference in its own currency.
 */
import { mount } from '@vue/test-utils';
import ProjectHostingOverview from '../../../../components/platform/billing/ProjectHostingOverview.vue';

const mockStore = { loading: {}, errors: {}, hosting: null, fetchHosting: jest.fn() };

jest.mock('../../../../stores/platform-billing', () => ({ usePlatformBillingStore: () => mockStore }));

function shownEvidence(evidence) {
  mockStore.hosting = {
    has_hosting: true,
    reconciliation_required: false,
    subscription: null,
    accounting_sources: [],
    evidence_groups: [{ id: 1, label: 'Ciclo 1', amounts_differ: true, statuses_differ: false, evidence }],
  };
  global.useI18n = () => ({ t: (key) => key, locale: { value: 'es-CO' } });
  global.useLocalePath = () => (path) => path;
  const wrapper = mount(ProjectHostingOverview, {
    props: { projectId: 5 },
    global: { stubs: { NuxtLink: { template: '<a><slot /></a>' } } },
  });
  return wrapper.findAll('li').map((row) => row.text().replace(/\s+/g, ' '));
}

describe('ProjectHostingOverview evidence', () => {
  it('shows an account in dollars as dollars, next to a payment in pesos', () => {
    // Falla si la cuenta en dólares vuelve a mostrarse con el signo de los pesos.
    const [payment, account] = shownEvidence([
      { kind: 'payment', id: 7, amount: '400000.00', currency: 'COP', status: 'paid' },
      { kind: 'account', id: 9, amount: '100.00', currency: 'USD', status: 'issued' },
    ]);

    expect(payment).toContain('· $ 400.000');
    expect(account).toContain('· US$ 100,00 ·');
  });
});
