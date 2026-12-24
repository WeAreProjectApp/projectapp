import { createPinia, setActivePinia } from 'pinia';
import { useProposalStore } from '../../stores/proposals';
import { create_request, get_request, patch_request } from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({ create_request: jest.fn(), get_request: jest.fn(), put_request: jest.fn(), patch_request: jest.fn(), delete_request: jest.fn() }));

const proposal = () => ({
  id: 3, title: 'Portal Atlas', proposal_source_hash: 'current-proposal-version',
  sections: [{ id: 10, title: 'Detalle técnico', proposal_source_hash: 'section-opened-version', content_json: { title: 'Versión guardada' } }],
  proposal_documents: [],
});

beforeEach(() => { jest.clearAllMocks(); setActivePinia(createPinia()); get_request.mockResolvedValue({ data: proposal() }); });

describe('Proposal shared document writes', () => {
  // Falla si un refresco de la propuesta reemplaza la versión que leyó el formulario y permite sobrescribir un cambio concurrente.
  it('preserves the form source version when saving metadata', async () => {
    const store = useProposalStore();
    store.currentProposal = proposal();
    patch_request.mockResolvedValue({ data: { ...proposal(), title: 'Atlas aprobado' } });

    const result = await store.updateProposal(3, { title: 'Atlas aprobado', source_hash: 'form-opened-version' });

    expect(patch_request).toHaveBeenCalledWith('proposals/3/update/', { title: 'Atlas aprobado', source_hash: 'form-opened-version' });
    expect(result).toMatchObject({ success: true, data: { title: 'Atlas aprobado' } });
    expect(store.currentProposal.title).toBe('Atlas aprobado');
  });

  // Falla si guardar una sección usa la versión de otra sección editada más recientemente.
  it('sends the source version belonging to the edited section', async () => {
    const store = useProposalStore();
    store.currentProposal = proposal();
    patch_request.mockResolvedValue({ data: { section: { id: 10, title: 'Alcance confirmado', content_json: { title: 'Alcance confirmado' } } }, headers: { 'x-proposal-version': 'section-saved-version' } });

    await store.updateSection(10, { title: 'Alcance confirmado' });

    expect(patch_request).toHaveBeenCalledWith('proposals/sections/10/update/', { title: 'Alcance confirmado', source_hash: 'section-opened-version' });
    expect(store.currentProposal.sections[0]).toEqual({ id: 10, title: 'Alcance confirmado', content_json: { title: 'Alcance confirmado' }, proposal_source_hash: 'section-saved-version' });
  });

  // Falla si el conflicto de versión destruye la edición local antes de que el usuario pueda revisarla.
  it('keeps the current section when a stale save is rejected', async () => {
    const store = useProposalStore();
    store.currentProposal = proposal();
    const errorLog = jest.spyOn(console, 'error').mockImplementation(() => {});
    patch_request.mockRejectedValue({ response: { status: 409, data: { detail: 'La fuente cambió.', code: 'proposal_source_changed' } } });

    const result = await store.updateSection(10, { title: 'Mi título pendiente' });

    expect(result).toMatchObject({ success: false, errors: { detail: 'La fuente cambió.', code: 'proposal_source_changed' } });
    expect(store.currentProposal.sections[0]).toEqual({ id: 10, title: 'Detalle técnico', proposal_source_hash: 'section-opened-version', content_json: { title: 'Versión guardada' } });
    expect(store.isUpdating).toBe(false);
    errorLog.mockRestore();
  });

  // Falla si una carga binaria omite el control de versión o lo reemplaza con el último dato visto por otro formulario.
  it('preserves the explicit source version in an attachment upload', async () => {
    const store = useProposalStore();
    store.currentProposal = proposal();
    const form = new FormData();
    form.append('source_hash', 'attachment-opened-version');
    form.append('title', 'Anexo firmado');
    form.append('file', new File(['annex'], 'anexo.pdf', { type: 'application/pdf' }));
    create_request.mockResolvedValue({ data: { id: 31, title: 'Anexo firmado' } });

    const result = await store.uploadProposalDocument(3, form);

    expect(create_request).toHaveBeenCalledWith('proposals/3/documents/upload/', form);
    expect(form.getAll('source_hash')).toEqual(['attachment-opened-version']);
    expect(result).toMatchObject({ success: true, data: { id: 31, title: 'Anexo firmado' } });
  });
});

const openedProposal = () => ({
  id: 3, title: 'Portal Atlas', proposal_source_hash: 'opened',
  sections: [
    { id: 10, title: 'Alcance', proposal_source_hash: 'opened' },
    { id: 11, title: 'Cronograma', proposal_source_hash: 'opened' },
  ],
});

// Like the real one: a single version for the whole proposal, and a save goes
// through only when it brings the current one.
function versionedServer() {
  const server = { version: 'opened', saved: [] };
  const save = async (url, { source_hash, ...fields }) => {
    if (source_hash !== server.version) {
      throw Object.assign(new Error('409'), {
        response: { status: 409, data: { detail: 'La propuesta cambió.', code: 'stale_source' } },
      });
    }
    const name = fields.title ?? fields.section_type;
    server.saved.push(name);
    server.version = `after ${name}`;
    const sectionId = Number(url.match(/sections\/(\d+)\//)?.[1]) || 12;
    return {
      data: url.includes('sections/')
        ? { section: { id: sectionId, ...fields } }
        : { ...openedProposal(), ...fields, proposal_source_hash: server.version },
      headers: { 'x-proposal-version': server.version },
    };
  };
  patch_request.mockImplementation(save);
  create_request.mockImplementation(save);
  return server;
}

describe('Proposal saves in a row', () => {
  // Falla si guardar una sección hace que la siguiente, o los datos generales, se rechacen como si los hubiera cambiado otro.
  it('saves two sections and then the general data opened before them', async () => {
    const store = useProposalStore();
    store.currentProposal = openedProposal();
    const server = versionedServer();

    await store.updateSection(10, { title: 'Alcance final', source_hash: 'opened' });
    await store.updateSection(11, { title: 'Cronograma final', source_hash: 'opened' });
    const general = await store.updateProposal(3, { title: 'Atlas final', source_hash: 'opened' });

    expect(server.saved).toEqual(['Alcance final', 'Cronograma final', 'Atlas final']);
    expect(general).toMatchObject({ success: true, data: { title: 'Atlas final' } });
  });

  // Falla si una sección recién agregada no se puede guardar porque llegó sin su versión.
  it('saves a section that was just added', async () => {
    const store = useProposalStore();
    store.currentProposal = openedProposal();
    const server = versionedServer();

    await store.createSection(3, 'timeline');
    await store.updateSection(12, { title: 'Cronograma nuevo' });

    expect(server.saved).toEqual(['timeline', 'Cronograma nuevo']);
    expect(store.currentProposal.sections.at(-1)).toMatchObject({ id: 12, title: 'Cronograma nuevo' });
  });

  // Falla si recordar los guardados propios deja pasar uno hecho encima de un cambio ajeno.
  it('still rejects a save over what somebody else changed meanwhile', async () => {
    const store = useProposalStore();
    store.currentProposal = openedProposal();
    const server = versionedServer();
    const errorLog = jest.spyOn(console, 'error').mockImplementation(() => {});

    await store.updateSection(10, { title: 'Alcance final' });
    server.version = 'changed by somebody else';
    const result = await store.updateSection(11, { title: 'Cronograma final' });

    expect(result).toMatchObject({ success: false, code: 'stale_source' });
    expect(server.saved).toEqual(['Alcance final']);
    errorLog.mockRestore();
  });

  // Falla si otro deshace un cambio nuestro y ni recargar alcanza para volver a guardar.
  it('saves again after a refresh brings back an earlier version', async () => {
    const store = useProposalStore();
    store.currentProposal = openedProposal();
    const server = versionedServer();
    get_request.mockResolvedValue({ data: openedProposal() });

    await store.updateSection(10, { title: 'Alcance final' });
    server.version = 'opened';
    await store.fetchProposal(3);
    await store.updateSection(11, { title: 'Cronograma final' });

    expect(server.saved).toEqual(['Alcance final', 'Cronograma final']);
  });
});

describe('Proposal saves at the same time', () => {
  // Falla si dos guardados lanzados a la vez salen con la misma versión y el segundo se rechaza.
  it('sends each one after the one before it', async () => {
    const store = useProposalStore();
    store.currentProposal = openedProposal();
    const server = versionedServer();

    const results = await Promise.all([
      store.updateSection(10, { title: 'Alcance final' }),
      store.updateSection(11, { title: 'Cronograma final' }),
      store.updateProposal(3, { title: 'Atlas final' }),
    ]);

    expect(server.saved).toEqual(['Alcance final', 'Cronograma final', 'Atlas final']);
    expect(results.map((result) => result.success)).toEqual([true, true, true]);
  });

  // Falla si un guardado que no llegó al servidor deja sin salir al que esperaba detrás.
  it('sends the next one even if the one before it fails', async () => {
    const store = useProposalStore();
    store.currentProposal = openedProposal();
    const server = versionedServer();
    const errorLog = jest.spyOn(console, 'error').mockImplementation(() => {});
    patch_request.mockRejectedValueOnce(new Error('Network Error'));

    const results = await Promise.all([
      store.updateSection(10, { title: 'Alcance final' }),
      store.updateSection(11, { title: 'Cronograma final' }),
    ]);

    expect(results.map((result) => result.success)).toEqual([false, true]);
    expect(server.saved).toEqual(['Cronograma final']);
    errorLog.mockRestore();
  });
});
