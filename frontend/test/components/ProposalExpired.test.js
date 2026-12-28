import { flushPromises, mount } from '@vue/test-utils';

const mockRequestMagicLink = jest.fn();

jest.mock('../../stores/proposals', () => ({
  useProposalStore: jest.fn(() => ({ requestMagicLink: mockRequestMagicLink })),
}));

import ProposalExpired from '../../components/BusinessProposal/ProposalExpired.vue';

const proposal = {
  client_name: 'John Doe',
  title: 'Web Project Proposal',
  seller_name: 'Jane Smith',
  expired_at: '2024-01-15T10:00:00Z',
  whatsapp_url: 'https://wa.me/123456789',
};

function mountProposalExpired(props = {}) {
  return mount(ProposalExpired, {
    props: { proposal, ...props },
  });
}

describe('ProposalExpired', () => {
  it('renders the section element', () => {
    const wrapper = mountProposalExpired();

    expect(wrapper.find('section').exists()).toBe(true);
  });

  it('renders the expired heading text', () => {
    const wrapper = mountProposalExpired();

    expect(wrapper.text()).toContain('ha expirado');
  });

  it('renders the client name in the heading', () => {
    const wrapper = mountProposalExpired();

    expect(wrapper.text()).toContain('John Doe');
  });

  // Falla si la página de una propuesta vencida vuelve a prometer en cuánto tiempo estará lista la nueva.
  it('offers a new proposal without a deadline', () => {
    const wrapper = mountProposalExpired();

    expect(wrapper.findAll('p').map(paragraph => paragraph.text()))
      .toContain('Escríbenos y te preparamos una nueva propuesta.');
    expect(wrapper.text()).not.toMatch(/\d+\s*(?:h|horas?|d[ií]as?)\b/i);
  });

  it('renders the magic link email form', () => {
    const wrapper = mountProposalExpired();

    expect(wrapper.find('form').exists()).toBe(true);
    expect(wrapper.find('input[type="email"]').exists()).toBe(true);
  });

  it('renders the submit button for magic link', () => {
    const wrapper = mountProposalExpired();

    expect(wrapper.find('button[type="submit"]').exists()).toBe(true);
  });

  it('renders whatsapp link when whatsapp_url is provided', () => {
    const wrapper = mountProposalExpired();

    const link = wrapper.findAll('a').find(a => a.attributes('href') === 'https://wa.me/123456789');
    expect(link).toBeTruthy();
  });

  // Bug caught: a request that never arrived tells the client to wait for an email that nobody sent.
  it('promises the link only when the request got through', async () => {
    const promise = 'Si tenemos propuestas asociadas a ese email, recibirás un enlace en breve.';
    mockRequestMagicLink.mockResolvedValueOnce({ success: false }).mockResolvedValueOnce({ success: true });
    const wrapper = mountProposalExpired();
    await wrapper.find('input[type="email"]').setValue('cliente@example.com');

    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(wrapper.find('[role="alert"]').text())
      .toBe('Puede ser un problema temporal de conexión. Intenta de nuevo en unos segundos.');
    expect(wrapper.text()).not.toContain(promise);

    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(wrapper.text()).toContain(promise);
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });
});
