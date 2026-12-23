/**
 * Every contact form sends a message once, also on a slow connection.
 *
 * The forms run with the real contacts store; only the HTTP call is replaced.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { createI18n, useI18n } from 'vue-i18n';
import contactEs from '../../locales/contact/es';

jest.mock('gsap', () => {
  const timeline = { to: () => timeline };
  const gsap = { to: () => {}, fromTo: () => {}, timeline: () => timeline };
  return { __esModule: true, default: gsap, gsap };
});
jest.mock('../../animations', () => ({ waveEmoji: () => {} }));
jest.mock('swiper/vue', () => ({
  Swiper: { name: 'Swiper', template: '<div><slot /></div>' },
  SwiperSlide: { name: 'SwiperSlide', template: '<div><slot /></div>' },
}));
jest.mock('swiper/modules', () => ({ Pagination: {} }));
jest.mock('swiper/css', () => {}, { virtual: true });
jest.mock('swiper/css/pagination', () => {}, { virtual: true });
jest.mock('../../stores/language', () => ({
  useLanguageStore: () => ({ currentLocale: require('vue').ref('es-co') }),
}));
jest.mock('../../composables/useMessages', () => ({
  useMessages: () => ({ messages: require('vue').ref({}) }),
  useGlobalMessages: () => ({ globalMessages: {} }),
}));
jest.mock('../../composables/useGtagConversions', () => ({
  useGtagConversions: () => ({ trackFormSubmission: () => {} }),
}));
jest.mock('../../stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
}));

global.useRouter = () => ({ push: () => {} });
global.useLocalePath = () => (path) => path;
global.useI18n = useI18n;

import ContactSection from '../../components/home/ContactSection.vue';
import ServicesCards from '../../components/home/ServicesCards.vue';
import ServicesCardsApps from '../../components/landing/ServicesCardsApps.vue';
import Email from '../../components/layouts/Email.vue';
import ContactPage from '../../components/pages/ContactPage.vue';

const { create_request } = require('../../stores/services/request_http');

const SEND = 'button[type="submit"]';
const MESSAGE = 'Necesito una tienda en línea';

const FORMS = [
  ['menu and footer dialog', Email],
  ['home cards', ServicesCards],
  ['landing cards', ServicesCardsApps],
  ['home section', ContactSection],
  ['contact page', ContactPage],
];

function mountForm(form) {
  const i18n = createI18n({ legacy: false, locale: 'es-co', messages: { 'es-co': { contact: contactEs } } });
  return mount(form, {
    props: form === Email ? { visible: true } : {},
    global: {
      plugins: [createPinia(), i18n],
      stubs: {
        Teleport: true,
        ClientOnly: { template: '<div><slot /></div>' },
        CompanyDetails: true,
      },
    },
  });
}

async function writeMessage(wrapper, message = MESSAGE) {
  await wrapper.get('input[type="text"]').setValue('Ana');
  await wrapper.get('input[type="email"]').setValue('ana@example.com');
  await wrapper.get('textarea').setValue(message);
}

async function send(wrapper) {
  await wrapper.get('form').trigger('submit');
  await flushPromises();
}

beforeEach(() => {
  create_request.mockReset();
  jest.spyOn(console, 'error').mockImplementation(() => {});
  jest.spyOn(console, 'log').mockImplementation(() => {});
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe('contact forms send each message once', () => {
  it.each(FORMS)('%s: stays locked while the message travels', async (_name, form) => {
    // Bug caught: on a slow connection, a second click sends the same message again.
    create_request.mockReturnValue(new Promise(() => {}));
    const wrapper = mountForm(form);
    await writeMessage(wrapper);

    await send(wrapper);
    await send(wrapper);

    expect(create_request).toHaveBeenCalledTimes(1);
    expect(wrapper.get(SEND).element.disabled).toBe(true);
  });

  // The contact page keeps its label and gives the same text as the reason it is locked.
  it.each(FORMS.filter(([, form]) => form !== ContactPage))('%s: says that the message arrived', async (_name, form) => {
    // Bug caught: it says "sending" for a message that was already received, for good if the confirmation page fails to open.
    create_request.mockResolvedValue({ data: { id: 1 } });
    const wrapper = mountForm(form);
    await writeMessage(wrapper);

    await send(wrapper);

    expect(wrapper.get(SEND).text()).toContain(contactEs.form.received);
  });

  it.each(FORMS)('%s: stays locked after the message is accepted', async (_name, form) => {
    // Bug caught: the button works again while the confirmation page opens.
    create_request.mockResolvedValue({ data: { id: 1 } });
    const wrapper = mountForm(form);
    await writeMessage(wrapper);

    await send(wrapper);
    await send(wrapper);

    expect(create_request).toHaveBeenCalledTimes(1);
    expect(wrapper.get(SEND).element.disabled).toBe(true);
  });

  it.each(FORMS)('%s: can send again after a failure', async (_name, form) => {
    // Bug caught: a failed message leaves the form locked until the page is reloaded.
    create_request.mockRejectedValueOnce(new Error('Network error')).mockResolvedValueOnce({ data: { id: 1 } });
    const wrapper = mountForm(form);
    await writeMessage(wrapper);

    await send(wrapper);
    expect(wrapper.get(SEND).element.disabled).toBe(false);
    await send(wrapper);

    expect(create_request).toHaveBeenCalledTimes(2);
  });
});

describe('contact dialog opened again', () => {
  async function reopen(dialog) {
    await dialog.setProps({ visible: false });
    await dialog.setProps({ visible: true });
  }

  it('is empty and ready for another message after one was sent', async () => {
    // Bug caught: the message already sent is still there, ready to go out twice.
    create_request.mockResolvedValue({ data: { id: 1 } });
    const dialog = mountForm(Email);
    await writeMessage(dialog);
    await send(dialog);

    await reopen(dialog);
    expect(dialog.get('textarea').element.value).toBe('');
    await writeMessage(dialog, 'Otra consulta');
    await send(dialog);

    expect(create_request.mock.calls.map(([, sent]) => sent.message)).toEqual([MESSAGE, 'Otra consulta']);
  });

  it('keeps what was written when it was closed without sending', async () => {
    // Bug caught: closing the dialog by accident loses the message.
    const dialog = mountForm(Email);
    await writeMessage(dialog);

    await reopen(dialog);

    expect(dialog.get('textarea').element.value).toBe(MESSAGE);
  });
});
