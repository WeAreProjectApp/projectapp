/**
 * ProjectChangeClientModal: the guided cascade for changing a project's
 * owner.
 *
 * Pins the agreed rules: the reason is chosen EVERY time (confirm stays
 * disabled until move/detach is picked — no preselection), the preview's
 * proposals, blocked and issued buckets are named before anything runs, client-history
 * blockers prevent applying, the payload carries the impact hash plus the
 * staleness ids the preview returned, and a 409
 * reloads the preview and drops the chosen mode instead of guessing.
 */
import { mount, flushPromises } from '@vue/test-utils';
import { setActivePinia, createPinia } from 'pinia';
import ProjectChangeClientModal from '../../components/panel/projects/ProjectChangeClientModal.vue';

jest.mock('../../stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  patch_request: jest.fn(),
}));

const mockNotifySuccess = jest.fn();
const mockNotifyWarning = jest.fn();
jest.mock('../../composables/usePanelNotify', () => ({
  usePanelNotify: () => ({ success: mockNotifySuccess, warning: mockNotifyWarning }),
}));

const { get_request, create_request } = require('../../stores/services/request_http');

const PROJECT = { id: 1, name: 'Vastago' };

const PREVIEW = {
  data: {
    project: { id: 1, name: 'Vastago' },
    current_client: { profile_id: 7, name: 'Pepito' },
    new_client: { profile_id: 9, name: 'Juanito' },
    can_apply: true,
    blockers: [],
    impact_hash: 'a'.repeat(64),
    hostings_move: [],
    incomes_move: [
      { id: 8, label: 'Fase 1', kind_label: 'Esperado', period_label: 'Julio 2026' },
    ],
    incomes_blocked: [],
    clientless: [],
    draft_accounts: [],
    issued_accounts: [],
    communication_threads_detaching: [
      { id: 44, title: 'Aprobación del alcance' },
    ],
    other_documents_count: 0,
    hosting_ids: [],
    income_ids: [8],
    communication_thread_ids: [44],
    totals: {
      move: 1, blocked: 0, clientless: 0, drafts: 0, issued: 0, communications: 1,
    },
  },
};

const BLOCKED_PREVIEW = {
  data: {
    ...PREVIEW.data,
    can_apply: false,
    blockers: [
      {
        code: 'client_change_financial_history',
        message: 'El proyecto tiene cuentas o hosting con historia financiera; no puede trasladarse a otro cliente.',
        resource_type: 'hosting_record',
        resource_id: 4,
        resolution: 'create_new_project',
      },
      {
        code: 'issue_client_transfer_history',
        message: 'El proyecto conserva bugs o solicitudes del cliente actual. Cambiar de cliente expondría esa historia.',
        resource_type: 'bug_report',
        resource_id: 15,
        resolution: 'create_new_project',
      },
    ],
    impact_hash: 'b'.repeat(64),
    hostings_move: [{ id: 4, label: 'Pepito — vastago.com' }],
    incomes_blocked: [
      {
        id: 9, label: 'Con cuenta', kind_label: 'Esperado',
        period_label: 'Agosto 2026', reason: 'Tiene una cuenta de cobro activa.',
      },
    ],
    issued_accounts: [{ id: 31, title: 'CC', public_number: 'PA-KO-001', status_label: 'Issued' }],
    hosting_ids: [4],
    income_ids: [8, 9],
    totals: {
      move: 2, blocked: 1, clientless: 0, drafts: 0, issued: 1, communications: 1,
    },
  },
};

const ClientAutocompleteStub = {
  name: 'ClientAutocomplete',
  props: ['modelValue', 'testId', 'placeholder', 'showLinkedHint'],
  emits: ['update:modelValue', 'select'],
  template: '<div data-testid="client-autocomplete-stub" />',
};

function mountModal(props = {}) {
  setActivePinia(createPinia());
  return mount(ProjectChangeClientModal, {
    props: { open: false, project: PROJECT, ...props },
    global: {
      stubs: {
        ClientAutocomplete: ClientAutocompleteStub,
        BaseModal: {
          props: ['modelValue', 'size', 'titleId'],
          emits: ['close'],
          template: '<div v-if="modelValue"><slot /><slot name="footer" /></div>',
        },
        BaseButton: {
          props: ['variant', 'size', 'disabled'],
          emits: ['click'],
          template:
            '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
        },
      },
    },
  });
}

async function openAndPickClient(wrapper) {
  await wrapper.setProps({ open: true });
  await flushPromises();
  const picker = wrapper.findComponent(ClientAutocompleteStub);
  await picker.vm.$emit('update:modelValue', 9);
  await picker.vm.$emit('select', { id: 9, name: 'Juanito' });
  await flushPromises();
}

const confirmButton = (wrapper) =>
  wrapper.find('[data-testid="project-change-client-confirm"]');

const reasons = (wrapper) =>
  wrapper.get('[data-testid="project-change-client-mode"]');

async function pickReason(wrapper, label) {
  await reasons(wrapper)
    .findAll('label')
    .find((option) => option.text().includes(label))
    .get('input')
    .setValue();
  await flushPromises();
}

// changeClient refetches the projects listing after applying.
function answerWith(preview) {
  get_request.mockImplementation((url) => (
    url.startsWith('projects/?')
      ? Promise.resolve({ data: { results: [], meta: {} } })
      : Promise.resolve(preview)
  ));
}

describe('ProjectChangeClientModal', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    get_request.mockResolvedValue(PREVIEW);
  });

  it('loads the labelled impact for the selected destination', async () => {
    get_request.mockResolvedValue(BLOCKED_PREVIEW);
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    expect(get_request).toHaveBeenCalledWith(
      'projects/1/change-client/preview/?client_profile_id=9',
    );
    const text = wrapper.find('[data-testid="project-change-client-preview"]').text();
    expect(text).toContain('vastago.com');
    expect(wrapper.find('[data-testid="project-change-client-blocked"]').text())
      .toContain('conservan su cliente');
    expect(wrapper.find('[data-testid="project-change-client-issued"]').text())
      .toContain('no se reasignan');
    expect(wrapper.find('[data-testid="project-change-client-communications"]').text())
      .toContain('conservan su cliente original');
  });

  it('prevents applying a preview blocked by client history', async () => {
    get_request.mockResolvedValue(BLOCKED_PREVIEW);
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    const alert = wrapper.get('[data-testid="project-change-client-blockers"]');
    expect(alert.get('h4').text()).toBe('No se puede cambiar el cliente de este proyecto');
    expect(alert.findAll('li').map((item) => item.text()))
      .toEqual(BLOCKED_PREVIEW.data.blockers.map((blocker) => blocker.message));
    expect(wrapper.get('[data-testid="project-change-client-resolution"]').text())
      .toBe('La historia financiera o de entregas queda con el cliente actual. Crea un proyecto nuevo para el cliente destino.');
    expect(wrapper.find('[data-testid="project-change-client-mode"]').exists()).toBe(false);
    expect(confirmButton(wrapper).attributes('disabled')).toBe('');

    await confirmButton(wrapper).trigger('click');
    await flushPromises();

    expect(create_request).not.toHaveBeenCalled();
    expect(wrapper.emitted('changed')).toBeUndefined();
  });

  it('names the proposal and what each reason does with it, choosing neither', async () => {
    get_request.mockResolvedValue({
      data: { ...PREVIEW.data, proposals: [{ id: 12, title: 'Sitio web de Vastago' }] },
    });
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    expect(wrapper.get('[data-testid="project-change-client-proposals"]').text())
      .toContain('Sitio web de Vastago');
    expect(reasons(wrapper).text())
      .toContain('Los registros, la propuesta y los recursos se van con el proyecto al nuevo cliente.');
    expect(reasons(wrapper).text())
      .toContain('Los recursos quedan archivados. El nuevo no ve la propuesta ni los recursos.');
    expect(reasons(wrapper).findAll('input').map((input) => input.element.checked))
      .toEqual([false, false]);
    expect(confirmButton(wrapper).attributes('disabled')).toBe('');
  });

  it('leaves the proposal, resource and test data lines out when the project has none', async () => {
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    expect(wrapper.get('[data-testid="project-change-client-preview"]').text()).toContain('Fase 1');
    expect(wrapper.find('[data-testid="project-change-client-proposals"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="project-change-client-resources"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="project-change-client-test-data"]').exists()).toBe(false);
  });

  it.each([
    ['one with a password', { count: 5, passwords: 1 }, 'Con contraseña: 1'],
    ['none with a password', { count: 5, passwords: 0 }, 'Ninguno tiene contraseña'],
  ])('counts the test data that all the cases share, %s', async (_label, testData, line) => {
    get_request.mockResolvedValue({ data: { ...PREVIEW.data, test_data: testData } });
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    const section = wrapper.get('[data-testid="project-change-client-test-data"]');
    expect(section.get('p').text()).toContain('Datos de prueba generales y de categoría (5)');
    expect(section.findAll('li').map((item) => item.text())).toEqual([line, 'Los de cada caso van con su propuesta']);
  });

  it('says what each reason does with the shared test data', async () => {
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    const [moved, detached] = reasons(wrapper).findAll('label').map((option) => option.text());
    expect(moved).toContain('Los datos de prueba generales y de categoría, también.');
    expect(detached).toContain('Los datos de prueba generales y de categoría quedan aparte, sólo para el equipo: si el proyecto vuelve a este cliente, no regresan solos.');
  });

  it.each([
    [
      'by type and count',
      { count: 4, files: [{ label: 'Contrato', count: 2 }, { label: 'Diseños', count: 1 }] },
      ['Contrato: 2 archivos', 'Diseños: 1 archivo'],
    ],
    ['as empty when nothing was uploaded', { count: 4, files: [] }, ['Sin archivos.']],
  ])('names the files of the project %s', async (_label, resources, lines) => {
    get_request.mockResolvedValue({ data: { ...PREVIEW.data, resources } });
    const wrapper = mountModal();

    await openAndPickClient(wrapper);

    const section = wrapper.get('[data-testid="project-change-client-resources"]');
    expect(section.get('p').text()).toContain('Recursos del proyecto (4)');
    expect(section.findAll('li').map((line) => line.text())).toEqual(lines);
  });

  it('counts the archived resources after passing the project to someone else', async () => {
    create_request.mockResolvedValue({
      data: {
        project: { id: 1 },
        moved: { hostings: 0, incomes: 0, draft_accounts: 0, proposals: 0 },
        detached: { hostings: 0, incomes: 1, draft_accounts: 0 },
        detached_communications: 0,
        archived_resources: 4,
        skipped: { issued_accounts: 0, clientless: 0, other_documents: 0 },
      },
    });
    answerWith(PREVIEW);
    const wrapper = mountModal();

    await openAndPickClient(wrapper);
    await pickReason(wrapper, 'El proyecto pasa a otro cliente');
    await confirmButton(wrapper).trigger('click');
    await flushPromises();

    expect(mockNotifySuccess).toHaveBeenCalledWith({
      title: '"Vastago" ahora es de Juanito',
      detail: '1 desvinculados · 4 recursos archivados',
    });
  });

  it('counts the test data set apart after passing the project to someone else', async () => {
    create_request.mockResolvedValue({
      data: {
        project: { id: 1 },
        moved: { hostings: 0, incomes: 0, draft_accounts: 0, proposals: 0 },
        detached: { hostings: 0, incomes: 0, draft_accounts: 0 },
        detached_communications: 0,
        archived_resources: 0,
        test_data_apart: 5,
        skipped: { issued_accounts: 0, clientless: 0, other_documents: 0 },
      },
    });
    answerWith(PREVIEW);
    const wrapper = mountModal();

    await openAndPickClient(wrapper);
    await pickReason(wrapper, 'El proyecto pasa a otro cliente');
    await confirmButton(wrapper).trigger('click');
    await flushPromises();

    expect(mockNotifySuccess).toHaveBeenCalledWith({
      title: '"Vastago" ahora es de Juanito',
      detail: '5 datos de prueba aparte, sólo para el equipo',
    });
  });

  // Falla si el equipo no se entera de que una propuesta movida sigue saludando a otra persona.
  it('names the moved proposals whose greeting is for someone else', async () => {
    create_request.mockResolvedValue({
      data: {
        project: { id: 1 },
        moved: { hostings: 0, incomes: 0, draft_accounts: 0, proposals: 1 },
        detached: { hostings: 0, incomes: 0, draft_accounts: 0 },
        detached_communications: 0,
        greetings_to_review: [{ proposal: 'Tienda en línea', greeting: 'Equipo de Pepito' }],
        skipped: { issued_accounts: 0, clientless: 0, other_documents: 0 },
      },
    });
    answerWith(PREVIEW);
    const wrapper = mountModal();

    await openAndPickClient(wrapper);
    await pickReason(wrapper, 'El cliente estaba mal puesto');
    await confirmButton(wrapper).trigger('click');
    await flushPromises();

    expect(mockNotifyWarning).toHaveBeenCalledWith({
      title: 'Revisa a quién saludan las propuestas que se movieron.',
      detail: '«Tienda en línea» saluda a «Equipo de Pepito»',
    });
  });

  it.each([
    ['the current preview', PREVIEW, { expected_impact_hash: PREVIEW.data.impact_hash }],
    ['a preview without a hash', { data: { ...PREVIEW.data, impact_hash: undefined } }, {}],
  ])('confirms the selected cascade using %s', async (_label, preview, impactPayload) => {
    create_request.mockResolvedValue({
      data: {
        project: { id: 1 },
        moved: { hostings: 0, incomes: 1, draft_accounts: 0, proposals: 1 },
        detached: { hostings: 0, incomes: 0, draft_accounts: 0 },
        detached_communications: 1,
        skipped: { issued_accounts: 0, clientless: 0, other_documents: 0 },
      },
    });
    answerWith(preview);
    const wrapper = mountModal();

    await openAndPickClient(wrapper);
    expect(confirmButton(wrapper).attributes('disabled')).toBe('');
    await pickReason(wrapper, 'El cliente estaba mal puesto');
    expect(confirmButton(wrapper).attributes('disabled')).toBeUndefined();
    await confirmButton(wrapper).trigger('click');
    await flushPromises();

    expect(create_request).toHaveBeenCalledWith('projects/1/change-client/', {
      client_profile_id: 9,
      mode: 'move',
      hosting_ids: [],
      income_ids: [8],
      communication_thread_ids: [44],
      ...impactPayload,
    });
    expect(mockNotifySuccess).toHaveBeenCalledWith({
      title: '"Vastago" ahora es de Juanito',
      detail: '2 movidos al nuevo cliente · 1 comunicaciones preservadas',
    });
    expect(wrapper.emitted('changed')).toHaveLength(1);
  });

  it('requires a fresh mode choice after a stale impact conflict', async () => {
    create_request.mockRejectedValue({
      response: {
        status: 409,
        data: {
          error: '1 registro se vinculó al proyecto después de la vista previa.',
          code: 'records_changed',
          changed_ids: [12],
        },
      },
    });
    const wrapper = mountModal();

    await openAndPickClient(wrapper);
    await pickReason(wrapper, 'El proyecto pasa a otro cliente');
    await confirmButton(wrapper).trigger('click');
    await flushPromises();

    expect(create_request.mock.calls[0][1].mode).toBe('detach');
    expect(wrapper.find('[data-testid="project-change-client-error"]').text())
      .toContain('cambiaron mientras confirmabas');
    // Two preview loads: the pick and the reload after the conflict.
    expect(get_request).toHaveBeenCalledTimes(2);
    expect(confirmButton(wrapper).attributes('disabled')).toBe('');
    expect(wrapper.emitted('changed')).toBeUndefined();
  });
});
