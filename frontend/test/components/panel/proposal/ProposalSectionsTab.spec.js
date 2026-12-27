/**
 * ProposalSectionsTab: when a fetch of the proposal resets the open drafts.
 *
 * The editor is a stub that prints the counter it receives: SectionEditor's own
 * suite covers what it does with it.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import ProposalSectionsTab from '../../../../components/panel/proposal/ProposalSectionsTab.vue';
import { useProposalStore } from '../../../../stores/proposals';

jest.mock('../../../../stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}));

jest.mock('vuedraggable', () => ({
  __esModule: true,
  default: {
    name: 'DraggableStub',
    props: ['modelValue'],
    template: `
      <div>
        <template v-for="(element, index) in modelValue || []" :key="element.id">
          <slot name="item" :element="element" :index="index" />
        </template>
      </div>
    `,
  },
}));

jest.mock('../../../../components/BusinessProposal/admin/SectionEditor.vue', () => ({
  __esModule: true,
  default: {
    name: 'SectionEditorStub',
    props: ['section', 'draftRefreshCount'],
    template: '<output data-testid="draft-refresh-count">{{ draftRefreshCount }}</output>',
  },
}));

// The section forms bring the emoji picker, which asks for indexedDB as soon as it loads; jsdom has none.
jest.mock('vue3-emoji-picker', () => ({
  __esModule: true,
  default: { name: 'EmojiPicker', template: '<div />' },
}));

const { get_request, create_request } = require('../../../../stores/services/request_http');

const proposal = {
  id: 7,
  status: 'negotiating',
  sections: [
    { id: 1, section_type: 'greeting', title: 'Saludo', order: 0, is_enabled: true, content_json: {} },
  ],
};

async function mountWithOpenSection() {
  setActivePinia(createPinia());
  get_request.mockResolvedValue({ data: proposal });
  create_request.mockResolvedValue({ data: { id: 30 } });
  const store = useProposalStore();
  store.currentProposal = proposal;
  const wrapper = mount(ProposalSectionsTab, {
    props: { proposal },
    global: { stubs: { ConfirmModal: true, BaseModal: true, Teleport: true } },
  });
  await wrapper.get('[data-testid="section-header-greeting"]').trigger('click');
  return { store, wrapper, count: () => wrapper.get('[data-testid="draft-refresh-count"]').text() };
}

describe('ProposalSectionsTab drafts', () => {
  beforeEach(() => jest.clearAllMocks());

  // Falla si subir un documento borra lo que se está escribiendo en una sección.
  it('keeps the open drafts when a document upload fetches the proposal', async () => {
    const { store, count } = await mountWithOpenSection();

    await store.uploadProposalDocument(proposal.id, new FormData());
    await flushPromises();

    expect(get_request).toHaveBeenCalledWith('proposals/7/detail/');
    expect(count()).toBe('0');
  });

  // Falla si «Descartar y actualizar» deja el borrador en la sección abierta.
  it('resets the open drafts after a confirmed discard', async () => {
    const { store, count } = await mountWithOpenSection();

    await store.fetchProposal(proposal.id, { discardDrafts: true });
    await flushPromises();

    expect(count()).toBe('1');
  });
});
