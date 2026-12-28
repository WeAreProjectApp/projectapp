/** An invented library, in the shapes the server gives to the team and to the client. */
export const LIBRARY_PROPOSAL = 911;

const names = (key, name, nameEn = '') => ({ key, name, name_es: '', name_en: nameEn });
const datum = (id, label, value, extra = {}) => ({ id, group: 1, label, value, has_password: false, ...extra });
const reader = { category: 'roles', subcategory: 'lector' };
const librarian = { category: 'roles', subcategory: 'bibliotecario' };
const key = (req) => `${LIBRARY_PROPOSAL}-${req}`;
const requirement = (id, title, extra) => ({
  key: key(id), id, proposal_id: LIBRARY_PROPOSAL, title, description: 'La persona busca un libro por su título.',
  roles: [], workflows: [], expected_result: 'Aparece el libro **con su estante**.', categories: [], test_data: [], overridden: [], uses: [], delivery: null, ...extra,
});
/** The account of the readers, seen from a requirement that points to it. */
const readerAccount = { ...datum('reader01', 'Cuenta', 'Ana Ruiz · `ana.ruiz@example.test`', { has_password: true }),
  from: { ...reader, name: 'Lector', name_es: '', name_en: 'Reader' } };

/** What the client reads. The team gets the same, with the fields that let it edit. */
export function clientLibrary() {
  return {
    count: 3,
    phases: [{ proposal_id: LIBRARY_PROPOSAL, title: 'Catálogo y préstamos', order: 1, count: 3 }],
    general: [datum('general1', 'Dirección', 'https://pruebas.example.test')],
    dimensions: [{
      ...names('roles', 'Roles', 'Roles'), count: 3, test_data: [], subcategories: [
        { ...names('lector', 'Lector', 'Reader'), count: 2, requirements: [key('REQ-001'), key('REQ-002')], references: [],
          test_data: [datum('reader01', 'Cuenta', 'Ana Ruiz · `ana.ruiz@example.test`', { has_password: true })] },
        { ...names('bibliotecario', 'Bibliotecario', 'Librarian'), count: 2, requirements: [key('REQ-003')], references: [key('REQ-002')], test_data: [] },
      ],
    }],
    requirements: [
      requirement('REQ-001', 'Buscar un libro', { categories: [reader], test_data: [datum('t1', 'Libro', '`LIB-0101`')],
        roles: [{ name: 'Lector', actions: '- Buscar por título\n- Filtrar por sala', visibility: 'Los libros disponibles' }] }),
      requirement('REQ-002', 'Reservar un libro prestado', { categories: [reader, librarian], uses: [readerAccount],
        workflows: [{ trigger: 'El lector pulsa «Reservar».', note: '', steps: ['Se comprueba el **préstamo**.', 'Se guarda su lugar.'] }] }),
      requirement('REQ-003', 'Prestar un ejemplar', { categories: [librarian], test_data: [
        datum('loan01', 'Prestar a', 'Juan Sebastián Mora · `juan.sebastian.mora@lectores.example.test`'),
        datum('loan02', 'Prestar a', 'Ana Lucía Vega · `ana.lucia.vega@lectores.example.test`')] }),
    ],
  };
}

const said = (decision, message = '') => ({ decision, message, version: 1, by: 'Nora Díaz', at: '2026-03-02T15:00:00Z', is_external: false });
const placeOf = (id, status, extra = {}) => ({ requirement_id: id, stage_id: 31, stage: 'Catálogo y préstamos', status, version: 1, edition: 1, answer: null, changed: null, ...extra });
/** Where each requirement is once it was delivered: one approved, one that waits and one with comments. */
const PLACES = {
  'REQ-001': placeOf(201, 'approved', { answer: said('approved'), approved: said('approved') }), 'REQ-002': placeOf(202, 'in_review'),
  'REQ-003': placeOf(203, 'objected', { answer: said('objected', 'No dice cuándo se devuelve.') }),
};

/** The same library after its delivery. The team also knows what is locked. */
export const delivered = (library, { team = false } = {}) => ({
  ...library,
  ...(team ? { client_visibility: {
    reason: null, client_reads_project: true, general: library.count, published: library.requirements.map((row) => row.id),
    levels: library.dimensions.flatMap((axis) => [
      { category: axis.key, count: axis.count },
      ...axis.subcategories.map((sub) => ({ category: axis.key, subcategory: sub.key, count: sub.count })),
    ]),
  } } : {}),
  requirements: library.requirements.map((row) => ({
    ...row, delivery: { ...PLACES[row.id], ...(team ? { project_id: 5, locked: PLACES[row.id].status === 'approved' } : {}) },
  })),
});

/** The stage of those requirements, the way the workspace of the deliveries sends it. */
export const deliveredStage = () => ({
  id: 31, key: 'entrega-1', title: 'Catálogo y préstamos', editorial_status: 'published', publication_id: 2, status: 'in_review', from_discovery: true, documents: [], messages: [],
  requirements: Object.entries(PLACES).map(([code, place]) => ({ id: place.requirement_id, key: code, review_status: place.status, documents: [], messages: [] })),
});

/** Whether each email or code keeps its copy button beside it, however long it is. */
export const copyButtonsBeside = (scope) => scope.locator('code').evaluateAll((chips) => chips.map((chip) => {
  const value = chip.getBoundingClientRect();
  const button = chip.parentElement.nextElementSibling.getBoundingClientRect();
  return button.left >= value.right && button.top < value.bottom && button.bottom > value.top;
}));

export function teamLibrary() {
  const library = clientLibrary();
  return {
    ...library,
    phases: library.phases.map((phase) => ({ ...phase, end_place: 'MÓDULO 2 · Devoluciones' })),
    requirements: library.requirements.map((row) => ({ ...row, etag: `e-${row.id}`, missing: [], internal_notes: '', module: '', module_place: 'MÓDULO 1 · Catálogo', priority: '', scope: '', verification: '', number: 1, edition: 1 })),
    dimensions: library.dimensions.map((axis) => ({ ...axis, client_visible: true })),
    categories_etag: 'c1', test_data_etag: 'd1', shared_catalog: false, text_locked: false, previous_version: [],
    notices: [{ rule: 'test_data_repeated', message: '«ana.ruiz@example.test» está en 2 casos. Escríbelo una sola vez en Roles › Lector.', requirement_ids: ['REQ-001', 'REQ-002'] }],
    project: { id: 5, name: 'Biblioteca del Parque' },
    client_visibility: { reason: null, client_reads_project: false, general: 0, levels: [], published: [] },
  };
}
