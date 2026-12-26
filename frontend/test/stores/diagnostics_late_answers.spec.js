import { createPinia, setActivePinia } from 'pinia';
import { useDiagnosticsStore } from '../../stores/diagnostics';
import { create_request, get_request, patch_request } from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({
  create_request: jest.fn(), delete_request: jest.fn(), get_request: jest.fn(), patch_request: jest.fn(), put_request: jest.fn(),
}));

const atlas = () => ({ id: 3, title: 'Diagnóstico Atlas', investment_amount: '100', sections: [] });
const brisa = () => ({ id: 4, title: 'Diagnóstico Brisa', investment_amount: '900', sections: [] });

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
  jest.clearAllMocks();
  setActivePinia(createPinia());
});

describe('Two diagnostics opened in a row', () => {
  // Falla si la respuesta del diagnóstico anterior, que llega tarde, saca de la pantalla el que se acaba de abrir.
  it('keeps the one opened last when the one before it answers later', async () => {
    const store = useDiagnosticsStore();
    const first = pending(get_request);
    const second = pending(get_request);
    const reads = [store.fetchDetail(3), store.fetchDetail(4)];

    second.answer(brisa());
    await reads[1];
    first.answer(atlas());
    const late = await reads[0];

    expect(store.current).toEqual(brisa());
    expect(late).toEqual({ success: true, data: atlas() });
  });

  // Falla si, por descartar respuestas viejas, un refresco que falló deja la página sin el diagnóstico que sí llegó.
  it('shows the diagnostic that did arrive when the refresh asked after it failed', async () => {
    const store = useDiagnosticsStore();
    const opening = pending(get_request);
    const refresh = pending(get_request);
    const reads = [store.fetchDetail(3), store.fetchDetail(3)];

    refresh.fail();
    await reads[1];
    opening.answer(atlas());
    await reads[0];

    expect(store.current).toEqual(atlas());
  });
});

describe('A diagnostic opened while another one is being saved', () => {
  // Falla si lo que contesta un envío o un guardado, que tarda, reemplaza al diagnóstico que se abrió mientras tanto.
  it.each([
    ['update', patch_request, [3, { title: 'Diagnóstico Atlas 2' }]],
    ['bulkUpdateSections', create_request, [3, []]],
    ['sendInitial', create_request, [3]],
    ['sendFinal', create_request, [3]],
    ['markInAnalysis', create_request, [3]],
  ])('stays on screen when %s answers', async (action, request, args) => {
    const store = useDiagnosticsStore();
    store.current = atlas();
    const change = pending(request);
    const saving = store[action](...args);

    store.current = brisa();
    change.answer({ ...atlas(), title: 'Diagnóstico Atlas 2' });
    const result = await saving;

    expect(store.current).toEqual(brisa());
    expect(result).toMatchObject({ success: true, data: { id: 3, title: 'Diagnóstico Atlas 2' } });
  });
});
