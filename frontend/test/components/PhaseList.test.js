// The drag gesture belongs to a browser. This stub stands in for it, and the test
// drives the two events vuedraggable emits on a drop: the reordered array, then `end`.
jest.mock('vuedraggable', () => ({
  __esModule: true,
  default: {
    name: 'DraggableStub',
    props: ['modelValue', 'disabled'],
    emits: ['update:modelValue', 'end'],
    template: '<div><template v-for="element in modelValue" :key="element.id"><slot name="item" :element="element" /></template></div>',
  },
}));

const mockStore = { reorderPhases: jest.fn(), removePhase: jest.fn() };
jest.mock('../../stores/platform-projects', () => ({ usePlatformProjectsStore: () => mockStore }));
jest.mock('../../stores/platform-auth', () => ({ usePlatformAuthStore: () => ({ isAdmin: true }) }));

// eslint-disable-next-line import/first
import { mount, flushPromises } from '@vue/test-utils';
// eslint-disable-next-line import/first
import PhaseList from '../../components/platform/projects/PhaseList.vue';

const DESIGN = { id: 11, order: 1, proposal: { id: 1, title: 'Diseño', total_amount: '100' } };
const BUILD = { id: 12, order: 2, proposal: { id: 2, title: 'Desarrollo', total_amount: '200' } };

const BOUND = 'Esta fase tiene entrega o hosting asociado. Conserva esas relaciones antes de desvincularla.';

const mountList = () => mount(PhaseList, { props: { projectId: 7, phases: [DESIGN, BUILD] } });

/** What vuedraggable does on a drop: hand over the reordered array, then say it ended. */
async function drop(wrapper, phases) {
  const drag = wrapper.findComponent({ name: 'DraggableStub' });
  await drag.vm.$emit('update:modelValue', phases);
  await drag.vm.$emit('end');
  await flushPromises();
}

describe('PhaseList', () => {
  beforeEach(() => {
    global.useI18n = () => ({ t: key => key });
    mockStore.reorderPhases.mockReset().mockResolvedValue({ success: true });
    mockStore.removePhase.mockReset().mockResolvedValue({ success: true });
    jest.spyOn(window, 'confirm').mockReturnValue(true);
  });

  afterEach(() => jest.restoreAllMocks());

  // Bug caught: the drop sends the order from before the drag, so the phases never change places.
  it('sends the phases in the order they were dropped', async () => {
    const wrapper = mountList();

    await drop(wrapper, [BUILD, DESIGN]);

    expect(mockStore.reorderPhases).toHaveBeenCalledWith(7, [{ id: 12, order: 1 }, { id: 11, order: 2 }]);
    expect(wrapper.emitted('changed')).toHaveLength(1);
  });

  // Bug caught: the server refuses the order and the screen keeps showing it as if it had been saved.
  it('goes back to the saved order and says so when the new one is not stored', async () => {
    mockStore.reorderPhases.mockRejectedValue(new Error('500'));
    const wrapper = mountList();

    await drop(wrapper, [BUILD, DESIGN]);

    expect(wrapper.find('[role="alert"]').text()).toBe('No se pudo guardar el orden de las fases. Inténtalo de nuevo.');
    expect(wrapper.text().indexOf('Diseño')).toBeLessThan(wrapper.text().indexOf('Desarrollo'));
    expect(wrapper.emitted('changed')).toBeUndefined();
  });

  // Bug caught: the phase stays there and nothing says why, or the team is told to try again what will never work.
  it.each([
    ['the reason of the server', BOUND, BOUND],
    ['a sentence instead of its code', 'phase_not_found', 'No se pudo quitar la fase. Inténtalo de nuevo.'],
  ])('shows %s when a phase is not removed', async (_what, detail, shown) => {
    mockStore.removePhase.mockRejectedValue({ response: { data: { detail } } });
    const wrapper = mountList();

    await wrapper.find('[data-testid="remove-phase-11"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[role="alert"]').text()).toBe(shown);
    expect(wrapper.text()).toContain('Diseño');
  });

  // Bug caught: an answer that is not a list throws in the middle of the render, and the links of the page stop working.
  it('shows the empty message when the answer is not a list', async () => {
    const wrapper = mountList();

    await wrapper.setProps({ phases: {} });

    expect(wrapper.text()).toContain('Este proyecto no tiene fases vinculadas todavía.');
  });
});
