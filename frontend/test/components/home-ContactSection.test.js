import { mount } from '@vue/test-utils';

global.useRouter = jest.fn(() => ({ push: jest.fn() }));
global.useLocalePath = jest.fn(() => (path) => path);

jest.mock('gsap', () => {
  const tl = {};
  tl.from = jest.fn(() => tl);
  tl.to = jest.fn(() => tl);
  tl.fromTo = jest.fn(() => tl);
  tl.add = jest.fn(() => tl);
  tl.play = jest.fn(() => tl);
  tl.kill = jest.fn(() => tl);
  tl.set = jest.fn(() => tl);
  const mock = {
    from: jest.fn(), to: jest.fn(), set: jest.fn(), fromTo: jest.fn(),
    timeline: jest.fn(() => tl),
    registerPlugin: jest.fn(), killTweensOf: jest.fn(), context: jest.fn(() => ({ revert: jest.fn() })),
  };
  return { __esModule: true, default: mock, gsap: mock, ...mock };
});

jest.mock('pinia', () => ({
  storeToRefs: jest.fn((store) => store),
  defineStore: jest.fn(),
}));

jest.mock('../../stores/language', () => ({
  useLanguageStore: jest.fn(() => ({ currentLocale: require('vue').ref('es-co') })),
}));

jest.mock('../../stores/contacts', () => ({
  useContactsStore: jest.fn(() => ({
    isSubmitting: require('vue').ref(false),
    submitSuccess: require('vue').ref(false),
    submitError: require('vue').ref(null),
    sendContact: jest.fn(() => Promise.resolve({ success: false })),
  })),
}));

jest.mock('../../composables/useMessages', () => ({
  useMessages: jest.fn(() => ({
    messages: require('vue').ref({
      contact_section: {
        title: 'Need a professional website?',
        subtitle: 'Tell us your idea.',
        form: {
          fullName: 'Full name',
          phone: 'Phone number',
          email: 'Your email',
          project: 'Tell us about your web project',
          budget: 'Estimated budget',
          submit: 'Send message',
          sending: 'Sending...',
        },
      },
    }),
  })),
}));

jest.mock('../../composables/useGtagConversions', () => ({
  useGtagConversions: jest.fn(() => ({ trackFormSubmission: jest.fn() })),
}));

import { nextTick, ref } from 'vue';
import ContactSection from '../../components/home/ContactSection.vue';
import { useContactsStore } from '../../stores/contacts';

function mountContactSection() {
  return mount(ContactSection, { global: { mocks: { $t: (key) => key } } });
}

describe('ContactSection (home) after the message is sent', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.clearAllTimers();
    jest.useRealTimers();
  });

  it('takes the visitor to the confirmation page', async () => {
    // Bug caught: the message is sent but the page stays as it was, so the visitor sends it again.
    const visited = [];
    global.useRouter.mockReturnValueOnce({ push: (path) => visited.push(path) });
    useContactsStore.mockReturnValueOnce({
      isSubmitting: ref(false),
      submitSuccess: ref(false),
      submitError: ref(null),
      sendContact: async () => ({ success: true, data: {} }),
    });
    const wrapper = mountContactSection();

    await wrapper.get('form').trigger('submit');
    await nextTick();
    jest.advanceTimersByTime(800);

    expect(visited).toEqual(['/es-co/contact-success']);
  });
});

describe('ContactSection (home)', () => {
  it('renders the section element', () => {
    const wrapper = mountContactSection();

    expect(wrapper.find('section').exists()).toBe(true);
  });

  it('renders the title text', () => {
    const wrapper = mountContactSection();

    expect(wrapper.text()).toContain('Need a professional website?');
  });

  it('renders the form', () => {
    const wrapper = mountContactSection();

    expect(wrapper.find('form').exists()).toBe(true);
  });

  it('renders the submit button', () => {
    const wrapper = mountContactSection();

    expect(wrapper.find('button[type="submit"]').exists()).toBe(true);
  });

  it('renders budget option buttons', () => {
    const wrapper = mountContactSection();

    const budgetButtons = wrapper.findAll('button[type="button"]');
    expect(budgetButtons.length).toBeGreaterThan(0);
  });
});
