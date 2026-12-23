/**
 * Tests for ContactSubmitError and the five contact forms that show it.
 *
 * The forms run with the real contacts store; only the HTTP call is replaced.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { createI18n, useI18n } from 'vue-i18n';
import contactEn from '../../locales/contact/en';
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

import ContactSubmitError from '../../components/ContactSubmitError.vue';
import ContactSection from '../../components/home/ContactSection.vue';
import ServicesCards from '../../components/home/ServicesCards.vue';
import ServicesCardsApps from '../../components/landing/ServicesCardsApps.vue';
import Email from '../../components/layouts/Email.vue';
import ContactPage from '../../components/pages/ContactPage.vue';

const { create_request } = require('../../stores/services/request_http');

const NOTICE = '[data-testid="contact-submit-error"]';
const WAIT_ES = 'Ya recibimos varios mensajes desde tu conexión. '
  + 'Inténtalo de nuevo en una hora o escríbenos a team@projectapp.co.';
const WAIT_EN = 'We already received several messages from your connection. '
  + 'Please try again in an hour or write to us at team@projectapp.co.';
const NOT_SENT_ES = 'No pudimos enviar tu mensaje. Por favor inténtalo de nuevo.';
const OVER_THE_LIMIT = { response: { status: 429, data: { code: 'contact_limit' } } };

const FORMS = [
  ['menu and footer dialog', Email],
  ['home cards', ServicesCards],
  ['landing cards', ServicesCardsApps],
  ['home section', ContactSection],
  ['contact page', ContactPage],
];

function contactI18n(locale) {
  return createI18n({
    legacy: false,
    locale,
    messages: { 'en-us': { contact: contactEn }, 'es-co': { contact: contactEs } },
  });
}

function mountForm(form, pinia = createPinia()) {
  return mount(form, {
    props: form === Email ? { visible: true } : {},
    global: {
      plugins: [pinia, contactI18n('es-co')],
      stubs: {
        Teleport: true,
        ClientOnly: { template: '<div><slot /></div>' },
        CompanyDetails: true,
      },
    },
  });
}

async function writeAndSend(wrapper) {
  await wrapper.get('input[type="text"]').setValue('Ana');
  await wrapper.get('input[type="email"]').setValue('ana@example.com');
  await wrapper.get('textarea').setValue('Necesito una tienda en línea');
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

describe('ContactSubmitError', () => {
  it('asks to wait in the language of the visitor', () => {
    // Bug caught: the visitor reads the English text of the API, or a broken email address.
    const wrapper = mount(ContactSubmitError, {
      props: { error: { code: 'contact_limit' } },
      global: { plugins: [contactI18n('en-us')] },
    });

    expect(wrapper.get(NOTICE).text()).toBe(WAIT_EN);
  });
});

describe('contact forms', () => {
  it.each(FORMS)('%s: asks a visitor over the limit to wait and keeps the message', async (_name, form) => {
    // Bug caught: the message is refused and the form stays silent, or loses what was written.
    create_request.mockRejectedValue(OVER_THE_LIMIT);
    const wrapper = mountForm(form);

    await writeAndSend(wrapper);

    expect(wrapper.get(NOTICE).text()).toBe(WAIT_ES);
    expect(wrapper.get('textarea').element.value).toBe('Necesito una tienda en línea');
  });

  it.each(FORMS)('%s: says that the message was not sent', async (_name, form) => {
    // Bug caught: the connection fails and the visitor believes that the message arrived.
    create_request.mockRejectedValue(new Error('Network error'));
    const wrapper = mountForm(form);

    await writeAndSend(wrapper);

    expect(wrapper.get(NOTICE).text()).toBe(NOT_SENT_ES);
  });

  it('keeps the failure of the dialog out of the form behind it', async () => {
    // Bug caught: every form of the page shows the error of the one that failed.
    create_request.mockRejectedValue(OVER_THE_LIMIT);
    const pinia = createPinia();
    const behind = mountForm(ContactSection, pinia);
    const dialog = mountForm(Email, pinia);

    await writeAndSend(dialog);

    expect(dialog.find(NOTICE).exists()).toBe(true);
    expect(behind.find(NOTICE).exists()).toBe(false);
  });

  it('removes the notice once the message goes through', async () => {
    // Bug caught: the old notice stays next to a message that was sent.
    create_request.mockRejectedValueOnce(OVER_THE_LIMIT).mockResolvedValueOnce({ data: { id: 1 } });
    const wrapper = mountForm(ContactSection);
    await writeAndSend(wrapper);
    expect(wrapper.find(NOTICE).exists()).toBe(true);

    await writeAndSend(wrapper);

    expect(wrapper.find(NOTICE).exists()).toBe(false);
  });
});
