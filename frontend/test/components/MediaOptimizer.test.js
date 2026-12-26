import { mount } from '@vue/test-utils';
import MediaOptimizer from '../../components/layouts/MediaOptimizer.vue';

function mountMediaOptimizer(props = {}) {
  return mount(MediaOptimizer, { props });
}

describe('MediaOptimizer', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.useRealTimers();
    document.body.replaceChildren();
  });

  it('mounts without errors', () => {
    const wrapper = mountMediaOptimizer();

    expect(wrapper.exists()).toBe(true);
  });

  it('renders a hidden wrapper div', () => {
    const wrapper = mountMediaOptimizer();

    const div = wrapper.find('div[style]');
    expect(div.exists()).toBe(true);
    expect(div.attributes('style')).toContain('display: none');
  });

  // ── lazy loading attributes ────────────────────────────────────────────────

  it('sets loading="lazy" on img elements after 500ms', () => {
    const img = document.createElement('img');
    document.body.appendChild(img);

    mountMediaOptimizer();
    jest.advanceTimersByTime(600);

    expect(img.getAttribute('loading')).toBe('lazy');
  });

  it('sets decoding="async" on img elements after 500ms', () => {
    const img = document.createElement('img');
    document.body.appendChild(img);

    mountMediaOptimizer();
    jest.advanceTimersByTime(600);

    expect(img.getAttribute('decoding')).toBe('async');
  });

  it('does not overwrite an existing loading attribute on img elements', () => {
    const img = document.createElement('img');
    img.setAttribute('loading', 'eager');
    document.body.appendChild(img);

    mountMediaOptimizer();
    jest.advanceTimersByTime(600);

    expect(img.getAttribute('loading')).toBe('eager');
  });

  it('sets preload="metadata" on video elements after 500ms', () => {
    const video = document.createElement('video');
    document.body.appendChild(video);

    mountMediaOptimizer();
    jest.advanceTimersByTime(600);

    expect(video.getAttribute('preload')).toBe('metadata');
  });

  it('does not overwrite an existing preload attribute on video elements', () => {
    const video = document.createElement('video');
    video.setAttribute('preload', 'auto');
    document.body.appendChild(video);

    mountMediaOptimizer();
    jest.advanceTimersByTime(600);

    expect(video.getAttribute('preload')).toBe('auto');
  });

  // ── videos stay ────────────────────────────────────────────────────────────

  // Falla si el video de una propuesta se apaga solo mientras el cliente lo ve,
  // o mientras mira otra parte.
  it.each([
    ['still on screen', [true]],
    ['scrolled out of sight', [true, false]],
  ])('keeps a video %s after ten minutes', (_label, sightings) => {
    // jsdom has no layout: this observer reports what the browser would.
    global.IntersectionObserver = class {
      constructor(report) { this.report = report; }
      observe(target) {
        sightings.forEach((isIntersecting) => this.report([{ target, isIntersecting }]));
      }
      disconnect() {}
    };
    const video = document.createElement('video');
    video.pause = () => {};
    video.load = () => {};
    video.setAttribute('src', '/propuesta.mp4');
    document.body.appendChild(video);

    mountMediaOptimizer();
    jest.advanceTimersByTime(10 * 60 * 1000);
    delete global.IntersectionObserver;

    expect(video.getAttribute('src')).toBe('/propuesta.mp4');
  });
});
