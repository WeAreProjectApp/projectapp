import { createPinia, setActivePinia } from 'pinia';
import { useDocumentStore } from '../../stores/documents';
import { create_request, get_request, patch_request } from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({
  create_request: jest.fn(), delete_request: jest.fn(), get_request: jest.fn(), patch_request: jest.fn(),
}));

const atlas = (title = 'Contrato Atlas') => ({ id: 3, title, content_markdown: '# Atlas' });
const brisa = () => ({ id: 4, title: 'Contrato Brisa', content_markdown: '# Brisa' });
const pdf = () => new File(['%PDF'], 'contrato.pdf', { type: 'application/pdf' });

// Un pedido que contesta cuando la prueba lo dice.
function pending(request) {
  const waiting = {};
  request.mockImplementationOnce(() => new Promise((resolve, reject) => {
    waiting.answer = (data) => resolve({ data });
    waiting.fail = () => reject(new Error('sin conexión'));
  }));
  return waiting;
}

beforeEach(() => {
  jest.resetAllMocks();
  setActivePinia(createPinia());
});

describe('Two documents opened in a row', () => {
  // Falla si la respuesta del documento anterior, que llega tarde, saca de la pantalla el que se acaba de abrir.
  it('keeps the one opened last when the one before it answers later', async () => {
    const store = useDocumentStore();
    const first = pending(get_request);
    const second = pending(get_request);
    const reads = [store.fetchDocument(3), store.fetchDocument(4)];

    second.answer(brisa());
    await reads[1];
    first.answer(atlas());
    const late = await reads[0];

    expect(store.currentDocument).toEqual(brisa());
    expect(late).toEqual({ success: true, data: atlas() });
  });

  // Falla si, por descartar respuestas viejas, un refresco que falló deja la página sin el documento que sí llegó.
  it('shows the document that did arrive when the refresh asked after it failed', async () => {
    const store = useDocumentStore();
    const opening = pending(get_request);
    const refresh = pending(get_request);
    const reads = [store.fetchDocument(3), store.fetchDocument(3)];

    refresh.fail();
    await reads[1];
    opening.answer(atlas());
    await reads[0];

    expect(store.currentDocument).toEqual(atlas());
  });
});

describe('A document opened while another one is being changed', () => {
  // Falla si lo que contesta un cambio, que tarda, reemplaza al documento que se abrió mientras tanto.
  it.each([
    ['the save of the one before', (store) => store.updateDocument(3, { title: 'Contrato Atlas 2' }, { refreshDetail: true })],
    ['a refresh of the one before', (store) => store.fetchDocument(3, { refresh: true })],
    ['the replacement of its PDF', (store) => store.replacePdf(3, pdf(), 1)],
    ['the creation of a PDF', (store) => store.createFromPdf(pdf(), { title: 'Contrato Atlas 2' })],
    ['the creation of a document', (store) => store.createFromMarkdown({ title: 'Contrato Atlas 2' })],
  ])('stays on screen when %s answers', async (_name, change) => {
    const answer = { data: atlas('Contrato Atlas 2') };
    [create_request, get_request, patch_request].forEach((request) => request.mockResolvedValue(answer));
    const store = useDocumentStore();
    store.currentDocument = atlas();
    const changing = change(store);

    store.currentDocument = brisa();
    const result = await changing;

    expect(store.currentDocument).toEqual(brisa());
    expect(result).toMatchObject({ success: true, data: { id: 3, title: 'Contrato Atlas 2' } });
  });

  // Falla si releer el documento anterior tapa el que está en pantalla: su editor se desmonta, y se pierde lo que se está escribiendo.
  it('stays in sight while the one before is read again', async () => {
    const store = useDocumentStore();
    store.currentDocument = brisa();
    const reading = pending(get_request);
    const refresh = store.fetchDocument(3, { refresh: true });

    expect(store.isLoading).toBe(false);
    reading.answer(atlas());
    await refresh;
    expect(store.currentDocument).toEqual(brisa());
  });

  // Falla si, por cuidar al que se abrió después, el refresco del que está en pantalla deja de mostrar lo guardado.
  it('shows what is stored now when the one on screen is refreshed', async () => {
    const store = useDocumentStore();
    store.currentDocument = atlas();
    get_request.mockResolvedValueOnce({ data: atlas('Contrato Atlas 2') });

    await store.fetchDocument(3, { refresh: true });

    expect(store.currentDocument).toEqual(atlas('Contrato Atlas 2'));
  });
});
