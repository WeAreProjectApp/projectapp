import { mount } from '@vue/test-utils';

jest.mock('../../../composables/useChartTheme', () => {
  const { ref } = require('vue');
  return {
    useChartTheme: () => ({
      palette: ref({
        measures: ['#1D4ED8', '#059669', '#B91C1C'],
        categorical: ['#1D4ED8', '#B45309', '#059669', '#7C3AED'],
      }),
      baseOptions: ref({ chart: {}, tooltip: {}, legend: {} }),
    }),
  };
});

import CardsStatsModal from '~/components/accounting/stats/CardsStatsModal.vue';

const SNAPSHOTS = [
  { id: 1, card_name: 'T.C 0064', snapshot_date: '2026-06-17', available_amount: '413226.00', debt_amount: '7586774.00' },
  { id: 2, card_name: 'T.C 0064', snapshot_date: '2026-07-01', available_amount: '500000.00', debt_amount: '7500000.00' },
];

function mountModal() {
  return mount(CardsStatsModal, {
    props: { open: true, snapshots: SNAPSHOTS },
    global: {
      stubs: {
        ClientOnly: { template: '<div><slot /></div>' },
        BaseModal: { props: ['modelValue'], template: '<div v-if="modelValue"><slot /></div>' },
        LazyApexChart: { props: ['options', 'series', 'type', 'height'], template: '<div />' },
      },
    },
  });
}

describe('CardsStatsModal', () => {
  // Bug caught: the history and the last cut printed the stored date («2026-07-01»).
  it('dates every cut the way the panel does, newest first', async () => {
    const wrapper = mountModal();

    await wrapper.find('[role="tablist"]').findAll('[role="tab"]')[2].trigger('click');

    expect(wrapper.get('[data-testid="stats-summary-strip"]').text()).toContain('Mié, 1 jul 2026');
    expect(wrapper.findAll('tbody tr').map((row) => row.findAll('td')[1].text()))
      .toEqual(['Mié, 1 jul 2026', 'Mié, 17 jun 2026']);
  });
});
