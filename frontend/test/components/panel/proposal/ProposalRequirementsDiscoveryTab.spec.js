import { flushPromises, mount } from '@vue/test-utils';
import PromptSubTabsPanel from '~/components/panel/PromptSubTabsPanel.vue';
import ProposalRequirementsDiscoveryTab from '~/components/panel/proposal/ProposalRequirementsDiscoveryTab.vue';

const mockFetch = jest.fn();
const mockDownload = jest.fn();
const mockCopy = jest.fn();
jest.mock('~/stores/proposals', () => ({
  useProposalStore: () => ({ fetchRequirementsDiscovery: mockFetch }),
}));
jest.mock('~/utils/downloadFile', () => ({
  downloadBlob: (...args) => mockDownload(...args),
}));
jest.mock('~/composables/usePanelNotify', () => ({
  usePanelNotify: () => ({ success: jest.fn(), error: jest.fn() }),
}));

const MARKDOWN = '\r\n### REQ-001 — Consultar\r\nUn resultado **visible**.  \r\n<script>no-renderizar</script>\r\n';

function render() {
  return mount(ProposalRequirementsDiscoveryTab, {
    props: { proposalId: 241 },
    global: {
      stubs: {
        BaseButton: { template: '<button><slot /></button>' },
        BaseSegmented: {
          props: ['options', 'modelValue'],
          emits: ['update:modelValue'],
          template: '<div><button v-for="option in options" :key="option.value" :data-testid="option.testId" @click="$emit(\'update:modelValue\', option.value)">{{ option.label }}</button></div>',
        },
      },
    },
  });
}

function blobContent(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsText(blob);
  });
}

it('only adds the requirements prompt to surfaces that supply its slot', async () => {
  const shared = { commercial: 'Prompt comercial', technical: 'Prompt técnico' };
  const legacy = mount(PromptSubTabsPanel, { props: { modelValue: 'commercial' }, slots: shared });
  expect(legacy.findAll('button')).toHaveLength(2);
  legacy.unmount();

  const proposal = mount(PromptSubTabsPanel, {
    props: { modelValue: 'commercial' },
    slots: { ...shared, requirements: 'Prompt funcional' },
  });
  await proposal.findAll('button')[2].trigger('click');
  expect(proposal.emitted('update:modelValue')).toEqual([['requirements']]);
  await proposal.setProps({ modelValue: 'requirements' });
  expect(proposal.text()).toContain('Prompt funcional');
  proposal.unmount();
});

describe('ProposalRequirementsDiscoveryTab', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockCopy.mockResolvedValue();
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: mockCopy } });
  });

  it('renders safe Markdown and uses the exact source for viewing, copying and downloading', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN } });
    const wrapper = render();
    await flushPromises();
    expect(mockFetch).toHaveBeenCalledWith(241);
    expect(wrapper.get('[data-testid="proposal-discovery-rendered"] h3').text()).toBe('REQ-001 — Consultar');
    expect(wrapper.get('[data-testid="proposal-discovery-rendered"] strong').text()).toBe('visible');
    expect(wrapper.find('script').exists()).toBe(false);

    await wrapper.get('[data-testid="proposal-discovery-show-source"]').trigger('click');
    expect(wrapper.get('[data-testid="proposal-discovery-source"]').element.textContent).toBe(MARKDOWN);
    await wrapper.findAll('button').find((button) => button.text() === 'Copiar Markdown').trigger('click');
    expect(mockCopy).toHaveBeenCalledWith(MARKDOWN);
    await wrapper.findAll('button').find((button) => button.text() === 'Descargar .md').trigger('click');
    const [file, filename] = mockDownload.mock.calls[0];
    expect(filename).toBe('levantamiento-requerimientos-241.md');
    expect(await blobContent(file)).toBe(MARKDOWN);
    wrapper.unmount();
  });

  it('recovers an unavailable request and shows a historical proposal without a document', async () => {
    mockFetch.mockRejectedValueOnce(new Error('unavailable')).mockResolvedValueOnce({ document: null });
    const wrapper = render();
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain('No se pudo cargar');
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('aún no tiene un levantamiento');
    expect(mockFetch).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });
});
