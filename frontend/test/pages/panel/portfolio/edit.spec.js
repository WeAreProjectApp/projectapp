/**
 * Edit page of a portfolio work, with the real store: only the server is simulated.
 *
 * The store is one for the whole visit and keeps the last work that was open, so
 * most cases open a work, leave it, and look at what the next page shows and saves.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

jest.mock('~/stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}));
jest.mock('vue-router', () => ({ onBeforeRouteLeave: jest.fn() }));

import UnsavedChangesNotice from '~/components/panel/UnsavedChangesNotice.vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import EditPage from '~/pages/panel/portfolio/[id]/edit.vue';
import { usePanelRefreshStore } from '~/stores/panel_refresh';
import { get_request, patch_request } from '~/stores/services/request_http';

const AURORA = { id: 1, title_es: 'Tienda Aurora', title_en: 'Aurora Store', slug: 'tienda-aurora', project_url: 'https://aurora.example.com' };
const BRISA = { id: 2, title_es: 'Clínica Brisa', title_en: 'Brisa Clinic', slug: 'clinica-brisa', project_url: 'https://brisa.example.com' };

/** An answer of the server that arrives when the case says so. */
function heldAnswer() {
  let arrive;
  let fail;
  const promise = new Promise((resolve, reject) => {
    arrive = (data) => resolve({ data });
    fail = () => reject(new Error('Network Error'));
  });
  return { promise, arrive, fail };
}

async function openWork(id) {
  global.useRoute = () => ({ params: { id: String(id) } });
  const wrapper = mount(EditPage, {
    shallow: true,
    global: {
      stubs: {
        NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        BaseToggle: true,
        ConfirmModal: true,
      },
    },
  });
  await flushPromises();
  return wrapper;
}

const titleOf = (wrapper) => wrapper.get('#portfolio-edit-title-es').element.value;
const publicLinkOf = (wrapper) => wrapper.find('a[target="_blank"]');

/** Pick a cover and let the server answer with the work as it is stored, now with that cover. */
async function uploadCover(wrapper) {
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ ...AURORA, cover_image_display: '/media/portfolio/cover/aurora.webp' }),
  });
  const picker = wrapper.get('input[type="file"]');
  Object.defineProperty(picker.element, 'files', { value: [new File(['img'], 'aurora.webp')] });
  await picker.trigger('change');
  await flushPromises();
}

describe('portfolio work edit page', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    jest.spyOn(console, 'error').mockImplementation(() => {});
    setActivePinia(createPinia());
    global.definePageMeta = jest.fn();
    global.useLocalePath = () => (path) => path;
  });

  afterEach(() => {
    usePanelNotify().clearAll();
    jest.restoreAllMocks();
    delete global.definePageMeta;
    delete global.useLocalePath;
    delete global.useRoute;
    delete global.fetch;
  });

  // Fails if a work that cannot be read leaves on screen, ready to be saved, the one
  // that was open before: another work, or this one as it was on the last visit.
  it.each([
    { before: 'another work', id: 2 },
    { before: 'the same work', id: 1 },
  ])('offers nothing to edit when the read fails and $before was open before', async ({ id }) => {
    get_request.mockResolvedValueOnce({ data: AURORA });
    (await openWork(1)).unmount();
    get_request.mockRejectedValueOnce(new Error('Network Error'));

    const wrapper = await openWork(id);

    expect(wrapper.find('form').exists()).toBe(false);
    expect(publicLinkOf(wrapper).exists()).toBe(false);
    expect(wrapper.get('[role="alert"]').text()).toContain('No se pudo cargar el proyecto.');
    wrapper.unmount();
  });

  // Fails if, while a work loads, the header links to the public page of the previous one.
  it('links to the public page of a work only once that work was read', async () => {
    get_request.mockResolvedValueOnce({ data: AURORA });
    (await openWork(1)).unmount();
    const answer = heldAnswer();
    get_request.mockReturnValueOnce(answer.promise);
    const wrapper = await openWork(2);
    expect(publicLinkOf(wrapper).exists()).toBe(false);

    answer.arrive(BRISA);
    await flushPromises();

    expect(publicLinkOf(wrapper).attributes('href')).toBe('/portfolio-works/clinica-brisa');
    wrapper.unmount();
  });

  // Fails if the answer of a work that was left behind fills the form of the open one:
  // saving would write there the data of the other.
  it('shows and saves its own data when the answer of another work arrives late', async () => {
    const late = heldAnswer();
    get_request.mockReturnValueOnce(late.promise);
    (await openWork(1)).unmount();
    get_request.mockResolvedValueOnce({ data: BRISA });
    patch_request.mockResolvedValueOnce({ data: BRISA });
    const wrapper = await openWork(2);

    late.arrive(AURORA);
    await flushPromises();
    expect(titleOf(wrapper)).toBe('Clínica Brisa');
    await wrapper.get('form').trigger('submit');
    await flushPromises();

    expect(patch_request).toHaveBeenCalledWith(
      'portfolio/admin/2/update/',
      expect.objectContaining({ title_es: 'Clínica Brisa', slug: 'clinica-brisa' }),
    );
    wrapper.unmount();
  });

  // Fails if a save that finishes after leaving its page replaces the work that is open now.
  it('keeps its own data when the save of another work finishes late', async () => {
    const lateSave = heldAnswer();
    get_request.mockResolvedValueOnce({ data: AURORA });
    patch_request.mockReturnValueOnce(lateSave.promise);
    const left = await openWork(1);
    await left.get('form').trigger('submit');
    left.unmount();
    get_request.mockResolvedValueOnce({ data: BRISA });
    const wrapper = await openWork(2);

    lateSave.arrive(AURORA);
    await flushPromises();

    expect(titleOf(wrapper)).toBe('Clínica Brisa');
    wrapper.unmount();
  });

  // Fails if a refresh that could not read anything passes for a good one.
  it('keeps what it had, and says so, when a refresh fails', async () => {
    get_request.mockResolvedValueOnce({ data: AURORA });
    const wrapper = await openWork(1);
    get_request.mockRejectedValueOnce(new Error('Network Error'));

    await usePanelRefreshStore().trigger();
    await flushPromises();

    expect(titleOf(wrapper)).toBe('Tienda Aurora');
    expect(usePanelNotify().notifications.value).toEqual([
      expect.objectContaining({ type: 'error', title: 'No se pudo volver a cargar el proyecto' }),
    ]);
    wrapper.unmount();
  });

  // Fails if a refresh that fails after leaving the page says, over the next one, that it shows old data.
  it('says nothing about a refresh that fails after leaving the page', async () => {
    const refresh = heldAnswer();
    get_request.mockResolvedValueOnce({ data: AURORA });
    const left = await openWork(1);
    get_request.mockReturnValueOnce(refresh.promise);
    usePanelRefreshStore().trigger();
    left.unmount();

    refresh.fail();
    await flushPromises();

    expect(get_request).toHaveBeenCalledTimes(2);
    expect(usePanelNotify().notifications.value).toEqual([]);
  });

  // Fails if the page keeps the address that was typed when the server stored another one.
  it('shows what the server stored after saving', async () => {
    get_request.mockResolvedValueOnce({ data: AURORA });
    patch_request.mockResolvedValueOnce({ data: { ...AURORA, slug: 'tienda-aurora-2' } });
    const wrapper = await openWork(1);

    await wrapper.get('form').trigger('submit');
    await flushPromises();

    expect(publicLinkOf(wrapper).attributes('href')).toBe('/portfolio-works/tienda-aurora-2');
    expect(wrapper.text()).toContain('Proyecto guardado correctamente.');
    wrapper.unmount();
  });

  // Fails if the answer of a save brings back the text that was corrected while it was on its way.
  it('keeps as not saved what is typed while a save is answering', async () => {
    const answer = heldAnswer();
    get_request.mockResolvedValueOnce({ data: AURORA });
    patch_request.mockReturnValueOnce(answer.promise);
    const wrapper = await openWork(1);
    await wrapper.get('#portfolio-edit-title-es').setValue('Tienda Aurora renovada');
    await wrapper.get('form').trigger('submit');
    await wrapper.get('#portfolio-edit-title-es').setValue('Tienda Aurora 2027');

    answer.arrive({ ...AURORA, title_es: 'Tienda Aurora renovada', title_en: 'Aurora Store, as stored' });
    await flushPromises();

    expect(titleOf(wrapper)).toBe('Tienda Aurora 2027');
    expect(wrapper.get('#portfolio-edit-title-en').element.value).toBe('Aurora Store, as stored');
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('Título (ES) sin guardar');
    wrapper.unmount();
  });

  // Fails if the cover that was just uploaded only appears after opening the work again.
  it('shows the cover that was just uploaded', async () => {
    get_request.mockResolvedValueOnce({ data: AURORA });
    const wrapper = await openWork(1);

    await uploadCover(wrapper);

    expect(wrapper.get('img[alt="Cover"]').attributes('src')).toBe('/media/portfolio/cover/aurora.webp');
    wrapper.unmount();
  });

  // Fails if uploading the cover brings back the stored texts over the ones typed and not saved yet.
  it('keeps what was typed and not saved when the cover is uploaded', async () => {
    get_request.mockResolvedValueOnce({ data: AURORA });
    const wrapper = await openWork(1);
    await wrapper.get('#portfolio-edit-title-es').setValue('Tienda Aurora renovada');

    await uploadCover(wrapper);

    expect(titleOf(wrapper)).toBe('Tienda Aurora renovada');
    expect(wrapper.getComponent(UnsavedChangesNotice).props('title')).toBe('Título (ES) sin guardar');
    wrapper.unmount();
  });
});
