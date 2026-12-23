/**
 * Tests for the platform layout — signing out.
 *
 * Nuxt auto-imports are stubbed as globals, mirroring the platform page tests.
 * The shell children are reduced to the `logout` event they emit; their own
 * specs cover the buttons that trigger it.
 */
const mockDepartures = [];
let mockAuth;

global.useHead = jest.fn();
global.useLocalePath = () => (path) => `/es-co${path}`;
global.useRoute = () => ({
  path: '/es-co/platform/projects',
  fullPath: '/es-co/platform/projects',
  params: {},
});
global.navigateTo = async (path, options) => {
  mockDepartures.push({ path, options, user: mockAuth.user });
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
jest.mock('~/stores/platform-features', () => ({
  usePlatformFeaturesStore: () => ({ routeAllowed: () => true, reset: () => {}, refresh: async () => true }),
}));
jest.mock('~/stores/platform-ai', () => ({ usePlatformAIStore: () => ({ reset: () => {} }) }));
jest.mock('~/stores/platform-chatbot', () => ({ usePlatformChatbotStore: () => ({ bindActor: () => {} }) }));
jest.mock('~/stores/platform-help', () => ({ usePlatformHelpStore: () => ({ reset: () => {} }) }));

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
import { reactive } from 'vue';
import PlatformLayout from '../../layouts/platform.vue';

describe('platform layout — signing out', () => {
  beforeEach(() => {
    mockDepartures.length = 0;
    mockAuth = reactive({
      user: { user_id: 7, avatar_display_url: '' },
      userInitials: 'CE',
      isClient: true,
      hydrate: () => {},
      logout() {
        this.user = null;
        this.isClient = false;
      },
    });
  });

  it.each(['sidebar', 'drawer'])('ends the session and reloads into the login page from the %s', async (origin) => {
    // Bug caught: an in-app redirect to login keeps the stores of the session that just ended.
    const wrapper = mount(PlatformLayout, {
      global: { stubs: { ClientOnly: true, NuxtLink: true, Teleport: true } },
    });

    await wrapper.get(`[data-testid="${origin}"]`).trigger('click');
    await flushPromises();

    expect(mockDepartures).toEqual([
      { path: '/es-co/platform/login', options: { external: true }, user: null },
    ]);
    wrapper.unmount();
  });
});
