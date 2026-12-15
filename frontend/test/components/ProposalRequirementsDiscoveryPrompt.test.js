import { flushPromises, mount } from '@vue/test-utils';
import ProposalRequirementsDiscoveryPrompt from '../../components/panel/proposal/ProposalRequirementsDiscoveryPrompt.vue';
import { get_request } from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({ get_request: jest.fn() }));
jest.mock('../../composables/usePanelNotify', () => ({
  usePanelNotify: () => ({ success: jest.fn(), error: jest.fn() }),
}));

function mountPrompt() {
  return mount(ProposalRequirementsDiscoveryPrompt, {
    global: {
      stubs: {
        BaseButton: { template: '<button><slot /></button>' },
        BaseTextarea: { props: ['modelValue'], template: '<textarea :value="modelValue" />' },
      },
    },
  });
}

describe('ProposalRequirementsDiscoveryPrompt', () => {
  beforeEach(() => get_request.mockReset());

  it('loads the current Panel guide before making it available for copying', async () => {
    get_request.mockResolvedValueOnce({ data: { prompt: '# Guía vigente de QA' } });
    const wrapper = mountPrompt();
    expect(wrapper.get('[role="status"]').text()).toContain('Cargando');
    expect(wrapper.get('button').attributes('disabled')).toBeDefined();

    await flushPromises();

    expect(get_request).toHaveBeenCalledWith('proposals/requirements-discovery/guide/');
    expect(wrapper.get('textarea').element.value).toBe('# Guía vigente de QA');
    expect(wrapper.get('button').attributes('disabled')).toBeUndefined();
  });

  it('offers a retry after a read failure', async () => {
    get_request.mockRejectedValueOnce(new Error('Guía no disponible'));
    get_request.mockResolvedValueOnce({ data: { prompt: 'Guía recuperada' } });
    const wrapper = mountPrompt();
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain('No se pudo cargar');

    await wrapper.get('button').trigger('click');
    await flushPromises();

    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(wrapper.get('textarea').element.value).toBe('Guía recuperada');
  });
});
