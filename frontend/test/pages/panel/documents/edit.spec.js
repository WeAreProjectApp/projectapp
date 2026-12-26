/**
 * Edit page of a document, with the real stores: only the server is simulated.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

jest.mock('~/stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}));
jest.mock('vue-router', () => ({ onBeforeRouteLeave: jest.fn() }));

import UnsavedChangesNotice from '~/components/panel/UnsavedChangesNotice.vue';
import EditPage from '~/pages/panel/documents/[id]/edit.vue';
import { useDocumentFolderStore } from '~/stores/document_folders';
import { useDocumentStateStore } from '~/stores/document_states';
import { useDocumentStore } from '~/stores/documents';
import { usePanelRefreshStore } from '~/stores/panel_refresh';
import { get_request } from '~/stores/services/request_http';

const DETAIL = 'documents/1/detail/';
const EMAIL_USAGE = 'documents/1/email-usage/';
const CONTRACT = {
  id: 1, title: 'Contrato de servicios', content_markdown: 'Contenido', client: null, project: null,
  folder: null, language: 'es', template_style: 'professional', notes: [], active_states: [],
};

/** What the server does differently in a case: address -> how it answers. */
let unusual;

function serve(address) {
  if (unusual[address]) return unusual[address]();
  if (address === DETAIL) return Promise.resolve({ data: CONTRACT });
  return Promise.resolve({ data: address.startsWith('documents/1/') ? { count: 0, results: [] } : [] });
}

async function openDocument() {
  const wrapper = mount(EditPage, {
    shallow: true,
    global: {
      stubs: {
        NuxtLink: { template: '<a><slot /></a>' },
        EntityHistoryTabs: { template: '<div><slot /></div>' },
        BaseActionMenu: true,
        BaseAlert: true,
        BaseBadge: true,
        BaseSegmented: true,
        BaseSkeleton: true,
        BaseToggle: true,
        ConfirmModal: true,
      },
    },
  });
  await flushPromises();
  return wrapper;
}

const titleOf = (wrapper) => wrapper.get('#edit-title');

describe('document edit page', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    setActivePinia(createPinia());
    unusual = {};
    get_request.mockImplementation(serve);
    global.definePageMeta = jest.fn();
    global.useI18n = () => ({ t: (key) => key });
    global.useLocalePath = () => (path) => path;
    global.useRoute = () => ({ params: { id: '1' }, query: {} });
    global.useRouter = () => ({ push: jest.fn(), replace: jest.fn() });
    global.useDocumentStore = useDocumentStore;
    global.useDocumentFolderStore = useDocumentFolderStore;
    global.useDocumentStateStore = useDocumentStateStore;
  });

  afterEach(() => {
    delete global.definePageMeta;
    delete global.useI18n;
    delete global.useLocalePath;
    delete global.useRoute;
    delete global.useRouter;
    delete global.useDocumentStore;
    delete global.useDocumentFolderStore;
    delete global.useDocumentStateStore;
  });

  // Fails if the form is filled only when the last request of a refresh answers, over what was typed meanwhile.
  it('keeps what is typed while the rest of a refresh is still answering', async () => {
    const wrapper = await openDocument();
    let answerUsage;
    unusual[DETAIL] = () => Promise.resolve({ data: { ...CONTRACT, language: 'en' } });
    unusual[EMAIL_USAGE] = () => new Promise((resolve) => {
      answerUsage = () => resolve({ data: { count: 0, results: [] } });
    });
    const refresh = usePanelRefreshStore().trigger();
    await flushPromises();

    await titleOf(wrapper).setValue('Escrito mientras tanto');
    answerUsage();
    await refresh;
    await flushPromises();

    expect(titleOf(wrapper).element.value).toBe('Escrito mientras tanto');
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('Título sin guardar');
    // What nobody touched does take what the server has now.
    expect(wrapper.get('aside select').element.value).toBe('en');
    wrapper.unmount();
  });
});
