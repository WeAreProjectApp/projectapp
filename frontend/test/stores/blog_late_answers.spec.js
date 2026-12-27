import { createPinia, setActivePinia } from 'pinia';
import { useBlogStore } from '../../stores/blog';
import { get_request, patch_request } from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({
  create_request: jest.fn(), delete_request: jest.fn(), get_request: jest.fn(), patch_request: jest.fn(),
}));

const atlas = () => ({ id: 3, slug: 'atlas', title_es: 'Artículo Atlas' });
const brisa = () => ({ id: 4, slug: 'brisa', title_es: 'Artículo Brisa' });

// Un pedido que contesta cuando la prueba lo dice.
function pending(request) {
  const waiting = {};
  request.mockImplementationOnce(() => new Promise((resolve, reject) => {
    waiting.answer = (data) => resolve({ data });
    waiting.fail = () => reject(new Error('sin conexión'));
  }));
  return waiting;
}

const originalFetch = global.fetch;

beforeEach(() => {
  jest.clearAllMocks();
  setActivePinia(createPinia());
});

afterEach(() => {
  global.fetch = originalFetch;
});

describe('Two posts opened in a row', () => {
  // Falla si la respuesta del artículo anterior, que llega tarde, reemplaza al que se acaba de abrir.
  it('keeps the one opened last when the one before it answers later', async () => {
    const store = useBlogStore();
    const first = pending(get_request);
    const second = pending(get_request);
    const reads = [store.fetchAdminPost(3), store.fetchAdminPost(4)];

    second.answer(brisa());
    await reads[1];
    first.answer(atlas());
    const late = await reads[0];

    expect(store.currentPost).toEqual(brisa());
    expect(late).toEqual({ success: true, data: atlas() });
  });

  // Falla si, por descartar respuestas viejas, un refresco que falló deja sin el artículo que sí llegó.
  it('shows the post that did arrive when the refresh asked after it failed', async () => {
    jest.spyOn(console, 'error').mockImplementation(() => {});
    const store = useBlogStore();
    const opening = pending(get_request);
    const refresh = pending(get_request);
    const reads = [store.fetchAdminPost(3), store.fetchAdminPost(3)];

    refresh.fail();
    await reads[1];
    opening.answer(atlas());
    await reads[0];

    expect(store.currentPost).toEqual(atlas());
  });
});

describe('The loading mark, which the screens of the blog share', () => {
  // Falla si la lectura que se dejó, al contestar, apaga el «Cargando» de la lista, que todavía no tiene sus posts.
  it('stays on for the list when a post asked before it answers', async () => {
    const store = useBlogStore();
    const left = pending(get_request);
    const list = pending(get_request);
    const reads = [store.fetchAdminPost(3), store.fetchAdminPosts()];

    left.answer(atlas());
    await reads[0];
    const meanwhile = store.isLoading;
    list.answer({ results: [atlas()] });
    await reads[1];

    expect([meanwhile, store.isLoading]).toEqual([true, false]);
  });
});

describe('A post opened while another one is being saved', () => {
  // Falla si lo que contesta un guardado, que tarda, reemplaza al artículo que se abrió mientras tanto.
  it('stays on screen when the save of the one before answers', async () => {
    const store = useBlogStore();
    store.currentPost = atlas();
    const change = pending(patch_request);
    const saving = store.updatePost(3, { title_es: 'Artículo Atlas 2' });

    store.currentPost = brisa();
    change.answer({ ...atlas(), title_es: 'Artículo Atlas 2' });
    const result = await saving;

    expect(store.currentPost).toEqual(brisa());
    expect(result).toMatchObject({ success: true, data: { id: 3, title_es: 'Artículo Atlas 2' } });
  });

  // Falla si la portada subida a un artículo, al terminar tarde, reemplaza al que se abrió mientras tanto.
  it('stays on screen when the cover of the one before finishes uploading', async () => {
    const store = useBlogStore();
    store.currentPost = atlas();
    let answer;
    global.fetch = jest.fn(() => new Promise((resolve) => {
      answer = (data) => resolve({ ok: true, json: () => Promise.resolve(data) });
    }));
    const uploading = store.uploadCoverImage(3, new File(['img'], 'cover.jpg', { type: 'image/jpeg' }));

    store.currentPost = brisa();
    answer({ ...atlas(), cover_image: '/media/cover.jpg' });
    const result = await uploading;

    expect(store.currentPost).toEqual(brisa());
    expect(result.success).toBe(true);
  });
});
