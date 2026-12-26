import { mount } from '@vue/test-utils';

jest.mock('gsap', () => ({
  __esModule: true,
  default: {
    to: jest.fn().mockReturnThis(),
    from: jest.fn().mockReturnThis(),
    set: jest.fn().mockReturnThis(),
    fromTo: jest.fn().mockReturnThis(),
    timeline: jest.fn(() => ({
      to: jest.fn().mockReturnThis(),
      from: jest.fn().mockReturnThis(),
      add: jest.fn().mockReturnThis(),
      play: jest.fn().mockReturnThis(),
      kill: jest.fn().mockReturnThis(),
    })),
    registerPlugin: jest.fn(),
    killTweensOf: jest.fn(),
    context: jest.fn(() => ({ revert: jest.fn() })),
  },
  TextPlugin: {},
}));

jest.mock('../../composables/useMessages', () => ({
  useMessages: jest.fn(() => ({
    messages: {
      value: {
        contract: {
          playReel: 'Play Reel',
          priceSubtitle: 'Get a custom quote.',
          ctaButton: 'Start Project',
        },
      },
    },
  })),
}));

// Mock asset imports
jest.mock('../../assets/images/home/services/contract/card-landing-design.webp', () => '/img/card.webp', { virtual: true });
jest.mock('../../assets/videos/presentationMobile.mp4', () => '/video/mobile.mp4', { virtual: true });

// jsdom has neither an observer nor video playback.
global.IntersectionObserver = jest.fn(() => ({
  observe: jest.fn(),
  disconnect: jest.fn(),
}));

Object.defineProperty(HTMLVideoElement.prototype, 'play', {
  configurable: true,
  value: jest.fn().mockResolvedValue(undefined),
});
Object.defineProperty(HTMLVideoElement.prototype, 'pause', {
  configurable: true,
  value: jest.fn(),
});

import ContractSection from '../../components/home/ContractSection.vue';

function mountContractSection(props = {}) {
  return mount(ContractSection, {
    props,
    global: {
      stubs: {
        VideoModal: { template: '<div class="video-modal-stub" />' },
        NuxtLink: { template: '<a v-bind="$attrs"><slot /></a>' },
      },
    },
  });
}

describe('ContractSection', () => {
  it('renders the contract section element', () => {
    const wrapper = mountContractSection();

    expect(wrapper.find('.contract-section').exists()).toBe(true);
  });

  it('renders the Play Reel button', () => {
    const wrapper = mountContractSection();

    expect(wrapper.text()).toContain('Play Reel');
  });

  it('renders Design heading text', () => {
    const wrapper = mountContractSection();

    expect(wrapper.text()).toContain('Design');
  });

  it('renders the contract card with background', () => {
    const wrapper = mountContractSection();

    expect(wrapper.find('.contract-card').exists()).toBe(true);
  });

  // Falla si abrir la landing baja el video sin que se llegue a ver: en un celular la tarjeta está oculta.
  it('downloads the video only for who gets to see the card', () => {
    const { play, pause } = HTMLVideoElement.prototype;
    play.mockClear();
    pause.mockClear();
    const wrapper = mountContractSection();
    const video = wrapper.get('video');
    const [report, options] = IntersectionObserver.mock.calls.at(-1);
    const { observe } = IntersectionObserver.mock.results.at(-1).value;

    expect(video.attributes('preload')).toBe('none');
    expect(video.attributes('autoplay')).toBeUndefined();
    expect(options.rootMargin).toBe('0px 0px 100% 0px');
    expect(observe).toHaveBeenCalledWith(video.element);
    expect(play).not.toHaveBeenCalled();

    report([{ isIntersecting: true }]);
    expect(play).toHaveBeenCalledTimes(1);

    report([{ isIntersecting: false }]);
    expect(pause).toHaveBeenCalledTimes(1);
  });
});
