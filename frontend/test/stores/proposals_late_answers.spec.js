import { createPinia, setActivePinia } from 'pinia';
import { useProposalStore } from '../../stores/proposals';
import {
  create_request, delete_request, get_request, patch_request, put_request,
} from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({
  create_request: jest.fn(), delete_request: jest.fn(), get_request: jest.fn(), patch_request: jest.fn(), put_request: jest.fn(),
}));

const atlas = () => ({
  id: 3, title: 'Portal Atlas', total_investment: '100', effective_total_investment: '100', sections: [{ id: 10, title: 'Alcance del portal' }],
});
const brisa = () => ({
  id: 4, title: 'Tienda Brisa', total_investment: '900', effective_total_investment: '900', sections: [{ id: 20, title: 'Alcance de la tienda' }],
});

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
  jest.spyOn(console, 'error').mockImplementation(() => {});
  setActivePinia(createPinia());
});

describe('Two proposals opened in a row', () => {
  // Falla si la respuesta de la propuesta anterior, que llega tarde, saca de la pantalla la que se acaba de abrir.
  it('keeps the one opened last when the one before it answers later', async () => {
    const store = useProposalStore();
    const first = pending(get_request);
    const second = pending(get_request);
    const reads = [store.fetchProposal(3), store.fetchProposal(4)];

    second.answer(brisa());
    await reads[1];
    first.answer(atlas());
    const late = await reads[0];

    expect(store.currentProposal).toEqual(brisa());
    expect(late).toEqual({ success: true, data: atlas() });
  });

  // Falla si terminar de subir o de borrar un documento de la anterior impide que se muestre la que se está abriendo.
  it.each([
    ['uploadProposalDocument', create_request, () => [3, new FormData()]],
    ['deleteProposalDocument', delete_request, () => [3, 8]],
  ])('shows the one opened last when %s reads the one before it again', async (action, request, args) => {
    const store = useProposalStore();
    store.currentProposal = atlas();
    const opening = pending(get_request);
    const read = store.fetchProposal(4);
    request.mockResolvedValueOnce({ data: {} });
    get_request.mockResolvedValueOnce({ data: atlas() });

    await store[action](...args());
    opening.answer(brisa());
    await read;

    expect(get_request.mock.calls.flat()).toEqual(['proposals/4/detail/', 'proposals/3/detail/']);
    expect(store.currentProposal).toEqual(brisa());
  });

  // Falla si volver a leer la anterior, que contesta tarde, tapa la que ya se abrió.
  it('keeps the one opened last when the one before it was read again and answers later', async () => {
    const store = useProposalStore();
    store.currentProposal = atlas();
    const opening = pending(get_request);
    const again = pending(get_request);
    const reads = [store.fetchProposal(4), store.fetchProposal(3, { refresh: true })];

    opening.answer(brisa());
    await reads[0];
    again.answer(atlas());
    await reads[1];

    expect(store.currentProposal).toEqual(brisa());
  });

  // Falla si, por descartar respuestas viejas, un refresco que falló deja la página sin la propuesta que sí llegó.
  it('shows the proposal that did arrive when the refresh asked after it failed', async () => {
    const store = useProposalStore();
    const opening = pending(get_request);
    const refresh = pending(get_request);
    const reads = [store.fetchProposal(3), store.fetchProposal(3)];

    refresh.fail();
    await reads[1];
    opening.answer(atlas());
    await reads[0];

    expect(store.currentProposal).toEqual(atlas());
  });
});

describe('A proposal opened while another one is being saved', () => {
  // Falla si lo que contesta un envío o un guardado, que tarda, reemplaza a la propuesta que se abrió mientras tanto.
  it.each([
    ['updateProposal', patch_request, [3, { title: 'Portal Atlas 2' }]],
    ['updateProposalFromJSON', put_request, [3, { sections: {} }]],
    ['sendProposal', create_request, [3]],
    ['sendMultiProposal', create_request, [3, [3, 5]]],
    ['resendProposal', create_request, [3]],
  ])('stays on screen when %s answers', async (action, request, args) => {
    const store = useProposalStore();
    store.currentProposal = atlas();
    const change = pending(request);
    const saving = store[action](...args);

    store.currentProposal = brisa();
    change.answer({ ...atlas(), title: 'Portal Atlas 2' });
    const result = await saving;

    expect(store.currentProposal).toEqual(brisa());
    expect(result).toMatchObject({ success: true, data: { id: 3, title: 'Portal Atlas 2' } });
  });

  // Falla si la sección o el total de una propuesta aparecen en la que se abrió mientras tanto.
  it.each([
    ['createSection', create_request, [3, 'timeline'], { section: { id: 12, section_type: 'timeline' } }],
    ['updateSection', patch_request, [10, { title: 'Alcance final' }], { section: { id: 10, title: 'Alcance final' } }],
    ['deleteSection', delete_request, [10], { deleted: true }],
  ])('keeps its own sections and total when %s answers', async (action, request, args, answer) => {
    const store = useProposalStore();
    store.currentProposal = atlas();
    const change = pending(request);
    const saving = store[action](...args);

    store.currentProposal = brisa();
    change.answer({ ...answer, proposal_totals: { total_investment: '150', effective_total_investment: '150' } });
    const result = await saving;

    expect(store.currentProposal).toEqual(brisa());
    expect(result.success).toBe(true);
  });

  // Falla si una sección que se guarda recién después de abrir otra propuesta (antes se pide su vista previa) le cambia el total a esa otra.
  it.each([
    ['updateSection', patch_request, [10, { title: 'Alcance final' }], { section: { id: 10, title: 'Alcance final' } }],
    ['deleteSection', delete_request, [10], { deleted: true }],
  ])('keeps its own total when %s is asked for a section it does not have', async (action, request, args, answer) => {
    const store = useProposalStore();
    store.currentProposal = brisa();
    request.mockResolvedValueOnce({
      data: { ...answer, proposal_totals: { total_investment: '150', effective_total_investment: '150' } },
    });

    const result = await store[action](...args);

    expect(store.currentProposal).toEqual(brisa());
    expect(result.success).toBe(true);
  });
});
