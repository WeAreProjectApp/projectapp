/**
 * Edit page of a blog post, with the real store: only the server is simulated.
 *
 * The page may stay open while the post goes live at its hour, or while somebody takes it down
 * from another place, so what matters here is what each save says about the publication.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

jest.mock('~/stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  put_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}));
jest.mock('vue-router', () => ({ onBeforeRouteLeave: jest.fn() }));

import EditPage from '~/pages/panel/blog/[id]/edit.vue';
import { get_request, patch_request } from '~/stores/services/request_http';

const DRAFT = {
  id: 1,
  title_es: 'Cómo elegir tu stack',
  title_en: 'How to choose your stack',
  slug: 'como-elegir-tu-stack',
  excerpt_es: 'Resumen.',
  excerpt_en: 'Summary.',
  is_published: false,
  published_at: null,
};
const SCHEDULED = { ...DRAFT, published_at: '2026-06-01T14:00:00Z' };
const LIVE = { ...SCHEDULED, is_published: true };

/** Nine in the morning, in the time of the computer: what the date field means. */
const NINE = new Date(2026, 6, 1, 9).toISOString();

async function openPost(post) {
  const answers = {
    'blog/admin/1/detail/': post,
    'blog/admin/json-template/': { _available_categories: [] },
    'linkedin/status/': { connected: false },
  };
  get_request.mockImplementation(async (url) => ({ data: answers[url] }));
  patch_request.mockImplementation(async (_url, sent) => ({ data: { ...post, ...sent } }));
  const wrapper = mount(EditPage, {
    shallow: true,
    global: {
      stubs: { BaseAlert: true, BaseRichTextEditor: true, BaseToggle: true, ConfirmModal: true },
    },
  });
  await flushPromises();
  return wrapper;
}

const correctTitle = (wrapper) => wrapper.get('#title_es').setValue('Título corregido');
const choose = (wrapper, mode) => wrapper.get(`input[type="radio"][value="${mode}"]`).setValue(true);
const pickNine = (wrapper) => wrapper.get('input[type="datetime-local"]').setValue('2026-07-01T09:00');

/** Save, and return what the server was asked to change. */
async function save(wrapper) {
  await wrapper.get('form').trigger('submit');
  await flushPromises();
  return patch_request.mock.lastCall[1];
}

describe('blog post edit page', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    setActivePinia(createPinia());
    global.definePageMeta = jest.fn();
    global.useLocalePath = () => (path) => path;
    global.useRoute = () => ({ params: { id: '1' }, query: {} });
  });

  afterEach(() => {
    delete global.definePageMeta;
    delete global.useLocalePath;
    delete global.useRoute;
  });

  // Fails if a correction also sends how the post was published when the page was opened: it takes down
  // one that went live at its hour since then, and brings back one that somebody took down.
  it.each([
    ['a draft', DRAFT],
    ['a scheduled post', SCHEDULED],
    ['a live post', LIVE],
  ])('leaves the publication of %s out of a correction', async (_label, post) => {
    const wrapper = await openPost(post);
    await correctTitle(wrapper);

    const sent = await save(wrapper);

    expect(sent.title_es).toBe('Título corregido');
    expect(sent).not.toHaveProperty('is_published');
    expect(sent).not.toHaveProperty('published_at');
    wrapper.unmount();
  });

  // Fails if what somebody chose to do with the post does not reach the server.
  it.each([
    ['publishes a draft', DRAFT, 'now', { is_published: true, published_at: null }],
    ['publishes a scheduled post before its hour', SCHEDULED, 'now', { is_published: true, published_at: null }],
    ['cancels a schedule', SCHEDULED, 'draft', { is_published: false, published_at: null }],
    ['takes down a live post', LIVE, 'draft', { is_published: false, published_at: null }],
  ])('%s', async (_label, post, mode, publication) => {
    const wrapper = await openPost(post);
    await choose(wrapper, mode);

    expect(await save(wrapper)).toMatchObject(publication);
    wrapper.unmount();
  });

  // Fails if a date chosen by hand does not travel, also when it is the only thing that changes.
  it.each([
    ['a scheduled post to another date', SCHEDULED],
    ['a live post to come back on a date', LIVE],
  ])('schedules %s', async (_label, post) => {
    const wrapper = await openPost(post);
    await choose(wrapper, 'schedule');
    await pickNine(wrapper);

    expect(await save(wrapper)).toMatchObject({ is_published: false, published_at: NINE });
    wrapper.unmount();
  });

  // Fails if the schedule travels again with the next correction: the post that went live at its hour comes down.
  it('sends a schedule once, and then only what changes', async () => {
    const wrapper = await openPost(DRAFT);
    await choose(wrapper, 'schedule');
    await pickNine(wrapper);
    expect(await save(wrapper)).toMatchObject({ is_published: false, published_at: NINE });

    await correctTitle(wrapper);
    const correction = await save(wrapper);
    expect(correction.title_es).toBe('Título corregido');
    expect(correction).not.toHaveProperty('is_published');
    expect(correction).not.toHaveProperty('published_at');

    await choose(wrapper, 'draft');
    expect(await save(wrapper)).toMatchObject({ is_published: false, published_at: null });
    wrapper.unmount();
  });

  // Fails if a date that was typed and left aside counts as a change of the publication.
  it('leaves the publication out when a schedule was started and dropped', async () => {
    const wrapper = await openPost(DRAFT);
    await choose(wrapper, 'schedule');
    await pickNine(wrapper);
    await choose(wrapper, 'draft');

    const sent = await save(wrapper);

    expect(sent.title_es).toBe('Cómo elegir tu stack');
    expect(sent).not.toHaveProperty('is_published');
    expect(sent).not.toHaveProperty('published_at');
    wrapper.unmount();
  });
});
