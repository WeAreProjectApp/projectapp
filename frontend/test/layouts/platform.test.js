/**
 * Tests for the platform layout — signing out, and what it draws while the server does not answer.
 *
 * Nuxt auto-imports are stubbed as globals, mirroring the platform page tests.
 * The shell children are reduced to the `logout` event they emit; their own
 * specs cover the buttons that trigger it.
 */
const mockDepartures = [];
let mockAuth;
let mockFeatures;
let mockArrive;

global.useHead = jest.fn();
global.useLocalePath = () => (path) => `/es-co${path}`;
const mockAddress = { path: '/es-co/platform/projects', fullPath: '/es-co/platform/projects', query: {}, hash: '', params: {} };
global.useRoute = () => mockAddress;
global.useRouter = () => ({ currentRoute: mockShallowRef(mockAddress) });
global.navigateTo = async (path, options) => {
  mockDepartures.push({ path, options, user: mockAuth.user });
  await mockArrive?.();
};

function mockShellChild(testId) {
  const { h } = require('vue');
  return {
    __esModule: true,
    default: {
      emits: ['logout', 'close', 'toggle-theme', 'open-theme-picker'],
      render() {
        return h('button', { 'data-testid': testId, onClick: () => this.$emit('logout') });
      },
    },
  };
}

function mockEmptyChild() {
  return { __esModule: true, default: { render: () => null } };
}

jest.mock('~/components/platform/PlatformSidebar.vue', () => mockShellChild('sidebar'));
jest.mock('~/components/platform/PlatformMobileDrawer.vue', () => mockShellChild('drawer'));
jest.mock('~/components/platform/AppiWidget.vue', () => mockEmptyChild());
jest.mock('~/components/platform/ThemePicker.vue', () => mockEmptyChild());
jest.mock('~/components/platform/PlatformHelpHost.vue', () => mockEmptyChild());
jest.mock('~/components/platform/PlatformHelpVideoModal.vue', () => mockEmptyChild());

jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => mockAuth }));
jest.mock('~/stores/platform-features', () => ({ usePlatformFeaturesStore: () => mockFeatures }));
jest.mock('~/stores/platform-ai', () => ({ usePlatformAIStore: () => ({ reset: () => {}, refreshCapabilities: async () => {} }) }));
jest.mock('~/stores/platform-chatbot', () => ({ usePlatformChatbotStore: () => ({ bindActor: () => {}, refreshCapabilities: async () => {} }) }));
jest.mock('~/stores/platform-help', () => ({ usePlatformHelpStore: () => ({ reset: () => {}, fetchHelp: async () => {} }) }));

jest.mock('~/composables/usePlatformHelp', () => ({ usePlatformHelp: () => ({}) }));
jest.mock('~/composables/usePlatformTheme', () => {
  const { ref } = require('vue');
  return { usePlatformTheme: () => ({ isDark: ref(false), toggle: () => {}, hydrate: () => {} }) };
});
jest.mock('~/composables/usePlatformSidebar', () => {
  const { ref } = require('vue');
  return {
    usePlatformSidebar: () => ({
      isCollapsed: ref(false),
      isMobileOpen: ref(false),
      hydrate: () => {},
      toggle: () => {},
      openMobile: () => {},
      closeMobile: () => {},
      setupResizeListener: () => {},
      cleanupResizeListener: () => {},
    }),
  };
});
jest.mock('~/composables/usePlatformCustomTheme', () => {
  const { ref } = require('vue');
  return {
    usePlatformCustomTheme: () => ({
      themeColor: ref(''),
      coverImage: ref(''),
      customCoverImageUrl: ref(''),
      hasTheme: ref(false),
      hasCover: ref(false),
      isCoverDark: ref(false),
      hydrate: () => {},
      release: () => {},
      applyTheme: () => {},
    }),
  };
});

import { flushPromises, mount } from '@vue/test-utils';
import { reactive, shallowRef as mockShallowRef } from 'vue';
import BaseButton from '../../components/base/BaseButton.vue';
import en from '../../locales/platformFeatures/en';
import es from '../../locales/platformFeatures/es';
import PlatformLayout from '../../layouts/platform.vue';

let wrapper;
const speak = (words) => { global.useI18n = () => ({ t: (key) => words[key.replace('platformFeatures.', '')] }); };
const open = () => {
  wrapper = mount(PlatformLayout, {
    slots: { default: '<textarea data-testid="page" />' },
    global: { components: { BaseButton }, stubs: { ClientOnly: true, NuxtLink: true, Teleport: true } },
  });
  return wrapper;
};
const drawn = () => ['platform-access-unchecked', 'sidebar', 'page'].filter((id) => wrapper.find(`[data-testid="${id}"]`).exists());
const press = (label) => wrapper.findAll('button').find((button) => button.text() === label).trigger('click');

beforeEach(() => {
  mockDepartures.length = 0;
  mockArrive = null;
  speak(es);
  mockFeatures = reactive({
    allowed: true, error: false, answers: true, routeAllowed() { return this.allowed; }, reset: () => {}, async refresh() { return this.answers; },
  });
  mockAuth = reactive({
    user: { user_id: 7, avatar_display_url: '' },
    userInitials: 'CE',
    accessToken: 'tok',
    hasValidatedSession: true,
    isClient: true,
    hydrate: () => {},
    logout() {
      this.user = null;
      this.accessToken = '';
      this.hasValidatedSession = false;
      this.isClient = false;
    },
  });
});

afterEach(() => {
  wrapper.unmount();
  delete global.useI18n;
});

describe('platform layout — signing out', () => {
  it.each(['sidebar', 'drawer'])('ends the session and reloads into the login page from the %s', async (origin) => {
    // Bug caught: an in-app redirect to login keeps the stores of the session that just ended.
    open();

    await wrapper.get(`[data-testid="${origin}"]`).trigger('click');
    await flushPromises();

    expect(mockDepartures).toEqual([
      { path: '/es-co/platform/login', options: { external: true }, user: null },
    ]);
  });
});

describe('platform layout — a session that the server has not checked', () => {
  beforeEach(() => { mockAuth.hasValidatedSession = false; });

  it('shows only the notice', () => {
    // Fails if the menu, the name or the page are drawn with the profile that the browser keeps.
    open();

    expect(drawn()).toEqual(['platform-access-unchecked']);
    expect(wrapper.get('[role="alert"]').text()).toContain('No pudimos comprobar tu acceso');
    expect(wrapper.text()).not.toContain('CE');
  });

  it('says it in the language of the page', () => {
    speak(en);
    open();

    expect(wrapper.get('h1').text()).toBe('We could not check your access');
    expect(wrapper.findAll('button').map((button) => button.text())).toEqual(['Try again', 'Sign out']);
  });

  it('goes through the guard again in the same address when it is asked to retry', async () => {
    open();

    await press('Reintentar');
    await flushPromises();

    expect(mockDepartures).toEqual([
      { path: { path: '/es-co/platform/projects', query: {}, hash: '', force: true }, options: { replace: true }, user: mockAuth.user },
    ]);
    expect(drawn()).toEqual(['platform-access-unchecked']);
  });

  it('draws nothing until the guard has finished', async () => {
    // Fails if the page opens as soon as the session is checked, before the role is.
    let finish;
    mockArrive = () => new Promise((resolve) => { finish = resolve; });
    open();
    await press('Reintentar');

    mockAuth.hasValidatedSession = true;
    await flushPromises();
    expect(drawn()).toEqual(['platform-access-unchecked']);

    finish();
    await flushPromises();
    expect(drawn()).toEqual(['sidebar', 'page']);
  });

  it('keeps the notice until the browser leaves when the person signs out', async () => {
    open();

    await press('Cerrar sesión');
    await flushPromises();

    expect(mockDepartures).toEqual([{ path: '/es-co/platform/login', options: { external: true }, user: null }]);
    expect(drawn()).toEqual(['platform-access-unchecked']);
  });

  it('decides nothing when the person comes back to the tab', async () => {
    // Fails if what is available, asked with the role that the browser keeps, takes the person out of the address.
    mockFeatures.allowed = false;
    open();

    window.dispatchEvent(new Event('focus'));
    await flushPromises();

    expect(drawn()).toEqual(['platform-access-unchecked']);
    expect(mockDepartures).toEqual([]);
  });
});

describe('platform layout — a page whose availability was not checked', () => {
  it('keeps the menu and shows the notice in the place of the page', () => {
    Object.assign(mockFeatures, { allowed: false, error: true });
    open();

    expect(drawn()).toEqual(['platform-access-unchecked', 'sidebar']);
  });

  it('draws neither the page nor the notice while the answer is on its way', () => {
    mockFeatures.allowed = false;
    open();

    expect(drawn()).toEqual(['sidebar']);
  });

  it('keeps what the person was writing when coming back to the tab in a bad moment', async () => {
    // Fails if a missed answer on focus takes the person out of the page.
    open();
    await wrapper.get('textarea').setValue('El botón no responde');
    Object.assign(mockFeatures, { answers: false, error: true });

    window.dispatchEvent(new Event('focus'));
    await flushPromises();

    expect(wrapper.get('textarea').element.value).toBe('El botón no responde');
    expect(mockDepartures).toEqual([]);
  });

  it('leaves the page when the server says that it is no longer available', async () => {
    open();
    mockFeatures.allowed = false;

    window.dispatchEvent(new Event('focus'));
    await flushPromises();

    expect(mockDepartures.map(({ path }) => path)).toEqual(['/es-co/platform/unavailable']);
  });
});
