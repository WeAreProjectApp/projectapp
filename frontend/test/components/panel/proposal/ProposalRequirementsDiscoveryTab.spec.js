import { flushPromises, mount } from '@vue/test-utils';
import PromptSubTabsPanel from '~/components/panel/PromptSubTabsPanel.vue';
import ProposalRequirementsDiscoveryTab from '~/components/panel/proposal/ProposalRequirementsDiscoveryTab.vue';

const mockFetch = jest.fn();
const mockSigned = jest.fn();
const mockNotify = { success: jest.fn(), error: jest.fn() };
const mockDownload = jest.fn();
const mockCopy = jest.fn();
const mockRoute = { query: {} };
jest.mock('vue-router', () => ({ useRoute: () => mockRoute }));
jest.mock('~/stores/services/request_http', () => ({ get_request: jest.fn(), create_request: jest.fn(), patch_request: jest.fn() }));
jest.mock('~/stores/proposals', () => ({
  useProposalStore: () => ({ fetchRequirementsDiscovery: mockFetch, fetchSignedDiscovery: mockSigned }),
}));
jest.mock('~/utils/downloadFile', () => ({
  downloadBlob: (...args) => mockDownload(...args),
}));
jest.mock('~/composables/usePanelNotify', () => ({
  usePanelNotify: () => mockNotify,
}));

const MARKDOWN = '\r\n### REQ-001 — Consultar\r\nUn resultado **visible**.  \r\n<script>no-renderizar</script>\r\n';

function render() {
  return mount(ProposalRequirementsDiscoveryTab, {
    props: { proposalId: 241 },
    global: {
      stubs: {
        BaseButton: { template: '<button><slot /></button>' },
        ProposalRequirementOutline: { name: 'ProposalRequirementOutline', props: ['focus'], emits: ['classify', 'document'], template: '<div data-testid="outline" />' },
        RequirementExplorer: { template: '<div data-testid="explorer" />' },
        RequirementDocumentReplace: { name: 'RequirementDocumentReplace', props: ['api', 'current', 'categoriesEtag'], emits: ['close', 'saved'], template: '<div />' },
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

async function openDocument(wrapper) {
  await wrapper.get('[data-testid="proposal-discovery-document"]').trigger('click');
  await flushPromises();
}

describe('ProposalRequirementsDiscoveryTab', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockRoute.query = {};
    mockCopy.mockResolvedValue();
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: mockCopy } });
  });

  it('renders safe Markdown and uses the exact source for viewing, copying and downloading', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN } });
    const wrapper = render();
    await openDocument(wrapper);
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

  // Lo firmado se baja byte por byte, y sólo se nombra si hay algo firmado.
  it('downloads the exact text that was signed', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN }, signed_copies: [{ id: 7, signed_at: '2026-03-02T15:00:00Z', revision: 'a' }] });
    mockSigned.mockResolvedValue({ markdown: 'Texto  \r\nfirmado' });
    const wrapper = render();
    await openDocument(wrapper);
    const signed = wrapper.get('[data-testid="proposal-discovery-signed"]');
    expect(signed.text()).toContain('Firmado o anexo el 2 de marzo de 2026');
    await signed.get('button').trigger('click');
    await flushPromises();
    const [file, filename] = mockDownload.mock.calls.at(-1);
    expect(mockSigned).toHaveBeenCalledWith(241, 7);
    expect(filename).toBe('levantamiento-firmado-241-2026-03-02.md');
    expect(await blobContent(file)).toBe('Texto  \r\nfirmado');
    wrapper.unmount();
  });

  // Se reemplaza el texto que se está viendo. Al guardar se lee otra vez, y se dice lo que no se reconoció.
  it('replaces the document that is on the page', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN, revision: 'r1' }, categories_etag: 'c1' });
    const wrapper = render();
    await openDocument(wrapper);
    await wrapper.get('[data-testid="proposal-discovery-replace"]').trigger('click');
    const dialog = wrapper.getComponent({ name: 'RequirementDocumentReplace' });
    expect(dialog.props()).toMatchObject({ current: { revision: 'r1' }, categoriesEtag: 'c1' });
    dialog.vm.$emit('saved', { notes_added: ['REQ-001'], notices: [{ message: 'El documento traía datos de prueba.' }] });
    await flushPromises();
    expect(mockFetch).toHaveBeenCalledTimes(2);
    expect(mockNotify.success).toHaveBeenCalledWith({ title: 'Levantamiento actualizado con el documento.',
      detail: 'Lo que no se reconoció quedó en las notas internas de REQ-001. El documento traía datos de prueba.' });
    expect(wrapper.findComponent({ name: 'RequirementDocumentReplace' }).exists()).toBe(false);
    wrapper.unmount();
  });

  it('loads the first document of a proposal', async () => {
    mockFetch.mockResolvedValue({ document: null });
    const wrapper = render();
    await openDocument(wrapper);
    expect(wrapper.get('[data-testid="proposal-discovery-replace"]').text()).toBe('Cargar un documento');
    await wrapper.get('[data-testid="proposal-discovery-replace"]').trigger('click');
    expect(wrapper.getComponent({ name: 'RequirementDocumentReplace' }).props('current')).toBeNull();
    wrapper.unmount();
  });

  // El aviso de la firma lleva hasta el documento, donde está lo firmado.
  it('goes from the outline to the document', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN } });
    const wrapper = render();
    wrapper.findComponent({ name: 'ProposalRequirementOutline' }).vm.$emit('document');
    await flushPromises();
    expect(wrapper.get('[data-testid="proposal-discovery-rendered"]').text()).toContain('Consultar');
    wrapper.unmount();
  });

  it('says that a signed copy could not be read', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN }, signed_copies: [{ id: 7, signed_at: '2026-03-02T15:00:00Z', revision: 'a' }] });
    mockSigned.mockRejectedValue(new Error('sin red'));
    const wrapper = render();
    await openDocument(wrapper);
    await wrapper.get('[data-testid="proposal-discovery-signed"] button').trigger('click');
    await flushPromises();
    expect(mockNotify.error).toHaveBeenCalledWith({ title: 'No se pudo descargar la copia firmada.' });
    wrapper.unmount();
  });

  it('recovers an unavailable request and shows a historical proposal without a document', async () => {
    mockFetch.mockRejectedValueOnce(new Error('unavailable')).mockResolvedValueOnce({ document: null });
    const wrapper = render();
    await openDocument(wrapper);
    expect(wrapper.get('[role="alert"]').text()).toContain('No se pudo cargar');
    await wrapper.get('[role="alert"] button').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('aún no tiene un levantamiento');
    expect(mockFetch).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  // De entrada se ve ordenado por categorías, y el documento no se pide hasta abrirlo.
  it('starts with the ordered reading', async () => {
    mockRoute.query = { caso: '241-REQ-002' };
    const wrapper = render();
    await flushPromises();
    expect(wrapper.getComponent({ name: 'ProposalRequirementOutline' }).props('focus')).toBe('241-REQ-002');
    expect(mockFetch).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  // Un enlace ya compartido con filtros sigue abriendo el explorador.
  it('keeps shared filters on the explorer', () => {
    mockRoute.query = { tab: 'requirements-discovery', ver: 'roles' };
    const wrapper = render();
    expect(wrapper.find('[data-testid="explorer"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it('opens the categories of an empty discovery', async () => {
    const wrapper = render();
    wrapper.getComponent({ name: 'ProposalRequirementOutline' }).vm.$emit('classify');
    await flushPromises();
    expect(wrapper.find('[data-testid="explorer"]').exists()).toBe(true);
    wrapper.unmount();
  });

  // Las líneas de categorías van en el texto: al volver de clasificar se lee otra vez.
  it('reads the document again every time it opens', async () => {
    mockFetch.mockResolvedValue({ document: { markdown: MARKDOWN } });
    const wrapper = render();
    await openDocument(wrapper);
    await wrapper.get('[data-testid="proposal-discovery-classify"]').trigger('click');
    await openDocument(wrapper);
    expect(mockFetch).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain('Se arma con los casos, siempre con lo último.');
    wrapper.unmount();
  });
});
