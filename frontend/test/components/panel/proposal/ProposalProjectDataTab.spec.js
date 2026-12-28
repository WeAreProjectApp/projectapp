import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const mockGetRequest = jest.fn();
const mockCreateRequest = jest.fn();

jest.mock('~/stores/services/request_http', () => ({
  get_request: (...args) => mockGetRequest(...args),
  create_request: (...args) => mockCreateRequest(...args),
  put_request: jest.fn(), patch_request: jest.fn(), delete_request: jest.fn(),
}));
jest.mock('~/composables/usePanelNotify', () => ({ usePanelNotify: () => ({ success: jest.fn(), error: jest.fn() }) }));
jest.mock('~/components/ui/ClientAutocomplete.vue', () => ({
  props: ['disabled', 'disabledReason', 'testId'],
  template: '<input :data-testid="testId" :disabled="disabled" :title="disabledReason" />',
}));

import ProposalProjectDataTab from '~/components/panel/proposal/ProposalProjectDataTab.vue';

const linkedProposal = {
  id: 117,
  status: 'accepted',
  client: { id: 61 },
  linked_project: { id: 14, name: 'Molinete' },
};

const contactForm = {
  client_id: 61,
  client_name: 'Molinete S.A.S.',
  client_email: 'contacto@example.test',
  client_phone: '+57 300 000 0000',
  client_company: 'Molinete',
};

function unlinkedProposal(status) {
  return { ...linkedProposal, status, linked_project: null };
}

function mountTab(props = {}) {
  const pinia = createPinia();
  setActivePinia(pinia);
  return mount(ProposalProjectDataTab, {
    props: { proposal: linkedProposal, form: { ...contactForm }, saving: false, ...props },
    global: {
      plugins: [pinia],
      stubs: {
        BaseInput: { props: ['modelValue', 'size', 'type'], emits: ['update:modelValue'], template: '<input v-bind="$attrs" :type="type" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
        BaseCheckbox: { props: ['modelValue'], emits: ['update:modelValue'], template: '<label v-bind="$attrs"><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" /><slot /></label>' },
        BaseButton: { props: ['disabled'], emits: ['click'], template: '<button role="button" v-bind="$attrs" :disabled="disabled" type="button" @click="$emit(\'click\')"><slot /></button>' },
        BaseSelect: { props: ['modelValue', 'disabled'], emits: ['update:modelValue'], template: '<select v-bind="$attrs" :disabled="disabled" :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value)"><slot /></select>' },
        BaseTextarea: { props: ['modelValue', 'disabled'], emits: ['update:modelValue'], template: '<textarea v-bind="$attrs" :disabled="disabled" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
      },
    },
  });
}

function buttonByName(wrapper, name) {
  return wrapper.findAll('[role="button"]').find((button) => button.text() === name);
}

describe('ProposalProjectDataTab', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockGetRequest.mockResolvedValue({ data: { results: [] } });
    Object.defineProperty(global, 'crypto', {
      configurable: true,
      value: { randomUUID: jest.fn(() => 'reassignment-request-117') },
    });
  });

  async function previewCatalogMove() {
    const project = { id: 15, name: 'Destino', status: 'active', client: { profile_id: 61 } };
    const approval = { source_etag: 'a', target_etag: 'b', preview_hash: 'preview', strategy: 'keep_target' };
    const impact = {
      source_project: { name: 'Origen' }, target_project: project, deliverable_ids: [], phase_ids: [31],
      approval_file_ids: [], impact_hash: 'a'.repeat(64), blockers: [],
      category_merge: {
        ...approval, requires_confirmation: true, incoming: [{ key: 'roles', name: 'Actores' }],
        collisions: [{ key: 'roles', incoming: 'Actores', existing: 'Perfiles', subcategories: ['docente'] }],
      },
    };
    mockGetRequest.mockResolvedValueOnce({ data: { results: [project] } }).mockResolvedValue({ data: impact });
    const wrapper = mountTab();
    await flushPromises();
    const field = name => wrapper.get('[data-testid="proposal-reassignment-' + name + '"]');
    await field('project').setValue('15');
    await field('reason').setValue('Corregir asociación');
    await field('preview').trigger('click');
    await flushPromises();
    return { wrapper, field, approval };
  }

  // El administrador debe conocer las coincidencias antes de autorizar la fusión.
  it('requires separate approval for the catalog collision', async () => {
    const { wrapper, field, approval } = await previewCatalogMove();
    expect(field('impact').text()).toContain('Actores → Perfiles');
    expect(field('impact').text()).toContain('docente');
    expect(field('confirm').element.disabled).toBe(true);
    await field('confirm').trigger('click');
    expect(mockCreateRequest.mock.calls).toEqual([]);
    await field('impact').get('input[type="checkbox"]').setValue(true);
    mockCreateRequest.mockResolvedValueOnce({ data: { proposal: linkedProposal } });
    await field('confirm').trigger('click');
    await flushPromises();
    expect(mockCreateRequest).toHaveBeenCalledWith('proposals/117/project-reassignment/', expect.objectContaining({
      category_merge: { ...approval, confirm: true }, expected_impact_hash: 'a'.repeat(64),
    }));
    wrapper.unmount();
  });

  // Una revisión posterior requiere volver a aceptar las coincidencias mostradas.
  it('clears merge approval when previewing another impact', async () => {
    const { wrapper, field } = await previewCatalogMove();
    await field('impact').get('input[type="checkbox"]').setValue(true);
    await field('preview').trigger('click');
    await flushPromises();
    expect(field('confirm').element.disabled).toBe(true);
    expect(field('impact').get('input[type="checkbox"]').element.checked).toBe(false);
    wrapper.unmount();
  });

  // Falla si el selector permite cambiar el propietario de un proyecto vinculado.
  it('locks the linked project owner and requests only that client projects', async () => {
    const wrapper = mountTab();
    await flushPromises();

    expect(mockGetRequest).toHaveBeenCalledWith('projects/', { params: { client_profile_id: 61 } });
    const owner = wrapper.get('[data-testid="proposal-edit-client-autocomplete"]');
    expect(owner.element.disabled).toBe(true);
    expect(owner.attributes('title')).toBe('Cambia el propietario desde Proyectos para conservar las relaciones.');
    wrapper.unmount();
  });

  // Falla si vincular el proyecto también bloquea correcciones de contacto del cliente.
  it('keeps contact snapshots editable and emits the scoped save', async () => {
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.get('[data-testid="edit-client-name"]').element.disabled).toBe(false);
    expect(wrapper.get('[data-testid="edit-client-email"]').element.disabled).toBe(false);
    expect(wrapper.get('[data-testid="edit-client-phone"]').element.disabled).toBe(false);
    expect(wrapper.get('[data-testid="edit-client-company"]').element.disabled).toBe(false);

    await buttonByName(wrapper, 'Guardar cliente').trigger('click');

    expect(wrapper.emitted('save-client')).toEqual([[]]);
    wrapper.unmount();
  });

  // Falla si el servidor rechaza el correo de un cliente nuevo y el motivo no queda junto al campo.
  it('says under the email why the client could not be saved with it', async () => {
    const reason = 'Ese correo ya es de «Ana Ruiz». Búscalo en la lista de clientes para usarlo.';
    const wrapper = mountTab({ proposal: unlinkedProposal('draft'), clientEmailError: reason });
    await flushPromises();

    const message = wrapper.get('[data-testid="edit-client-email-error"]');
    expect(message.text()).toBe(reason);
    expect(wrapper.get('[data-testid="edit-client-email"]').attributes('aria-describedby')).toBe(message.attributes('id'));
    wrapper.unmount();
  });

  // Falla si «Guardar cliente» cambia de cliente sin decir antes qué pasa con su contrato.
  it.each([
    ['another client is picked', 62, true],
    ['a new client is being created', null, true],
    ['the client is the same', 61, false],
  ])('says what happens to the contract only when it changes hands: %s', async (_label, clientId, told) => {
    const proposal = { ...unlinkedProposal('negotiating'), contract_signer_on_client_change: 'kept' };
    const wrapper = mountTab({ proposal, form: { ...contactForm, client_id: clientId } });
    await flushPromises();

    expect(wrapper.find('[data-testid="proposal-contract-signer-notice"]').exists()).toBe(told);
    expect(wrapper.text().includes('El contrato ya se firmó o se envió')).toBe(told);
    wrapper.unmount();
  });

  // Falla si dice que los correos están pausados mientras la propuesta tiene a quién escribir, si no nombra la dirección que se usa
  // (en el campo hay otra, sin guardar), o si habla del cliente que ya no está elegido.
  it.each([
    ['the proposal has one of its own', 'ana@example.com', 61, true, false],
    ['the proposal has none either', '', 61, false, true],
    ['the one of the proposal is made up', 'cliente_61@temp.example.com', 61, false, true],
    ['another client is picked', 'ana@example.com', 62, false, false],
  ])('says where the mail goes when the client has no email: %s', async (_label, address, clientId, goes, paused) => {
    const proposal = {
      ...unlinkedProposal('viewed'), client: { id: 61, is_email_placeholder: true }, client_email: address,
    };
    const wrapper = mountTab({ proposal, form: { ...contactForm, client_id: clientId } });
    await flushPromises();

    expect(wrapper.text().includes('los correos de esta propuesta van a ana@example.com.')).toBe(goes);
    expect(wrapper.text().includes('las automatizaciones de correo están pausadas')).toBe(paused);
    wrapper.unmount();
  });

  // Falla si Guardar permite editar un snapshot mientras la petición está en curso.
  it('disables the contact fieldset while saving', async () => {
    const wrapper = mountTab({ saving: true });
    await flushPromises();

    expect(wrapper.get('fieldset').element.disabled).toBe(true);
    expect(wrapper.get('[data-testid="edit-client-name"]').element.matches(':disabled')).toBe(true);
    expect(wrapper.get('[data-testid="edit-client-email"]').element.matches(':disabled')).toBe(true);
    expect(wrapper.get('[data-testid="edit-client-phone"]').element.matches(':disabled')).toBe(true);
    expect(wrapper.get('[data-testid="edit-client-company"]').element.matches(':disabled')).toBe(true);
    wrapper.unmount();
  });

  // Falla si el selector ofrece el proyecto actual, uno archivado o un proyecto de otro cliente.
  it('shows only active projects from the linked client as reassignment targets', async () => {
    mockGetRequest.mockResolvedValueOnce({ data: { results: [
      { id: 14, name: 'Molinete actual', status: 'active', client: { profile_id: 61 } },
      { id: 15, name: 'Molinete destino', status: 'active', client: { profile_id: 61 } },
      { id: 16, name: 'Molinete archivado', status: 'archived', client: { profile_id: 61 } },
      { id: 17, name: 'Otro cliente', status: 'active', client: { profile_id: 99 } },
    ] } });
    const wrapper = mountTab();
    await flushPromises();

    const options = Array.from(wrapper.get('[data-testid="proposal-reassignment-project"]').element.options);
    expect(options.map((option) => option.value)).toEqual(['', '15']);
    expect(options.map((option) => option.text)).toEqual(['Seleccionar proyecto', 'Molinete destino']);
    wrapper.unmount();
  });

  // Falla si un impacto con dependencias permite ejecutar una reasignación incompleta.
  it('shows preview blockers and prevents confirmation', async () => {
    mockGetRequest
      .mockResolvedValueOnce({ data: { results: [{ id: 15, name: 'Molinete destino', status: 'active', client: { profile_id: 61 } }] } })
      .mockResolvedValueOnce({ data: {
        source_project: { id: 14, name: 'Molinete actual' }, target_project: { id: 15, name: 'Molinete destino' },
        deliverable_ids: [71], phase_ids: [31], approval_file_ids: [], impact_hash: 'a'.repeat(64),
        blockers: [{ code: 'unowned_resources', message: 'Hay recursos sin propietario.' }],
      } });
    const wrapper = mountTab();
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-project"]').setValue('15');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir proyecto creado por error');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="proposal-reassignment-impact"]').text()).toContain('Hay recursos sin propietario.');
    const confirm = wrapper.get('[data-testid="proposal-reassignment-confirm"]');
    expect(confirm.element.disabled).toBe(true);
    await confirm.trigger('click');
    expect(mockCreateRequest).toHaveBeenCalledTimes(0);
    wrapper.unmount();
  });

  // Falla si un 500 obliga a repetir la previsualización y pierde el identificador idempotente.
  it('retries a server failure with the reviewed request identifier', async () => {
    const impact = {
      source_project: { id: 14, name: 'Molinete actual' }, target_project: { id: 15, name: 'Molinete destino' },
      deliverable_ids: [71], phase_ids: [31], approval_file_ids: [208], impact_hash: 'b'.repeat(64), blockers: [],
    };
    mockGetRequest
      .mockResolvedValueOnce({ data: { results: [{ id: 15, name: 'Molinete destino', status: 'active', client: { profile_id: 61 } }] } })
      .mockResolvedValueOnce({ data: impact });
    mockCreateRequest
      .mockRejectedValueOnce({ response: { status: 500, data: { detail: 'Temporalmente no disponible' } } })
      .mockResolvedValueOnce({ data: { proposal: { id: 117, linked_project: { id: 15, name: 'Molinete destino' } } } });
    const wrapper = mountTab();
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-project"]').setValue('15');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir proyecto creado por error');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();

    await wrapper.get('[data-testid="proposal-reassignment-confirm"]').trigger('click');
    await flushPromises();
    expect(wrapper.get('[data-testid="proposal-reassignment-impact"]').text()).toContain('Molinete actual → Molinete destino');

    await wrapper.get('[data-testid="proposal-reassignment-confirm"]').trigger('click');
    await flushPromises();
    const payload = {
      target_project_id: 15,
      reason: 'Corregir proyecto creado por error',
      expected_impact_hash: 'b'.repeat(64),
      request_id: 'reassignment-request-117',
    };
    expect(mockCreateRequest.mock.calls).toEqual([
      ['proposals/117/project-reassignment/', payload],
      ['proposals/117/project-reassignment/', payload],
    ]);
    expect(wrapper.find('[data-testid="proposal-reassignment-impact"]').exists()).toBe(false);
    wrapper.unmount();
  });

  // Falla si un error al revisar el impacto deja disponible una reasignación sin revisión válida.
  it('keeps reassignment confirmation unavailable when the impact preview fails', async () => {
    mockGetRequest
      .mockResolvedValueOnce({ data: { results: [{ id: 15, name: 'Molinete destino', status: 'active', client: { profile_id: 61 } }] } })
      .mockRejectedValueOnce({ response: { status: 503, data: { detail: 'No se pudo revisar el impacto.' } } });
    const wrapper = mountTab();
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-project"]').setValue('15');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir proyecto creado por error');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe('No se pudo revisar el impacto.');
    expect(wrapper.find('[data-testid="proposal-reassignment-impact"]').exists()).toBe(false);
    expect(mockCreateRequest).toHaveBeenCalledTimes(0);
    wrapper.unmount();
  });

  // Falla si un conflicto de relaciones conserva un impacto que ya no puede confirmarse.
  it('invalidates a reviewed impact after a reassignment conflict', async () => {
    const impact = {
      source_project: { id: 14, name: 'Molinete actual' }, target_project: { id: 15, name: 'Molinete destino' },
      deliverable_ids: [71], phase_ids: [31], approval_file_ids: [], impact_hash: 'c'.repeat(64), blockers: [],
    };
    mockGetRequest
      .mockResolvedValueOnce({ data: { results: [{ id: 15, name: 'Molinete destino', status: 'active', client: { profile_id: 61 } }] } })
      .mockResolvedValueOnce({ data: impact });
    mockCreateRequest.mockRejectedValueOnce({ response: { status: 409, data: { detail: 'El impacto cambió; revísalo otra vez.' } } });
    const wrapper = mountTab();
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-project"]').setValue('15');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir proyecto creado por error');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-confirm"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe('El impacto cambió; revísalo otra vez.');
    expect(wrapper.find('[data-testid="proposal-reassignment-impact"]').exists()).toBe(false);
    wrapper.unmount();
  });

  // Falla si editar el motivo conserva un impacto calculado con razones distintas.
  it('invalidates a reviewed impact when the reassignment reason changes', async () => {
    const impact = {
      source_project: { id: 14, name: 'Molinete actual' }, target_project: { id: 15, name: 'Molinete destino' },
      deliverable_ids: [71], phase_ids: [31], approval_file_ids: [], impact_hash: 'c'.repeat(64), blockers: [],
    };
    mockGetRequest
      .mockResolvedValueOnce({ data: { results: [{ id: 15, name: 'Molinete destino', status: 'active', client: { profile_id: 61 } }] } })
      .mockResolvedValueOnce({ data: impact });
    const wrapper = mountTab();
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-project"]').setValue('15');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir proyecto creado por error');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();
    expect(wrapper.get('[data-testid="proposal-reassignment-impact"]').text()).toContain('Molinete actual → Molinete destino');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir la asignación tras revisar el conflicto');
    await flushPromises();
    expect(wrapper.find('[data-testid="proposal-reassignment-impact"]').exists()).toBe(false);
    wrapper.unmount();
  });

  // Falla si un catálogo de proyectos inaccesible parece vacío pero habilita una reasignación.
  it('shows the project catalog failure without enabling reassignment', async () => {
    mockGetRequest.mockRejectedValueOnce({ response: { status: 503 } });
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe('No se pudieron cargar los proyectos. Vuelve a abrir esta página para reintentar.');
    const options = Array.from(wrapper.get('[data-testid="proposal-reassignment-project"]').element.options);
    expect(options.map((option) => option.value)).toEqual(['']);
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Corregir proyecto creado por error');
    expect(wrapper.get('[data-testid="proposal-reassignment-preview"]').element.disabled).toBe(true);
    expect(mockCreateRequest).toHaveBeenCalledTimes(0);
    wrapper.unmount();
  });

  // Falla si Datos bloquea el cliente de un draft o permite iniciar una revisión antes de negociar.
  it('keeps draft client data editable while review remains unavailable', async () => {
    const wrapper = mountTab({ proposal: unlinkedProposal('draft') });
    await flushPromises();

    expect(wrapper.get('[data-testid="proposal-edit-client-autocomplete"]').element.disabled).toBe(false);
    expect(['edit-client-name', 'edit-client-email', 'edit-client-phone', 'edit-client-company']
      .map((testId) => wrapper.get(`[data-testid="${testId}"]`).element.disabled)).toEqual([false, false, false, false]);
    const review = buttonByName(wrapper, 'Revisar cliente, proyecto y documentos');
    expect(review.element.disabled).toBe(true);
    expect(review.attributes('disabled-reason')).toBe('La revisión del proyecto está disponible cuando la propuesta está en negociación o aceptada.');
    expect(mockGetRequest).toHaveBeenCalledTimes(0);
    expect(mockCreateRequest).toHaveBeenCalledTimes(0);
    wrapper.unmount();
  });

  // Falla si un estado elegible sin proyecto no abre el flujo de revisión inicial.
  it.each(['negotiating', 'accepted'])('emits initial project review for an unlinked %s proposal', async (status) => {
    const wrapper = mountTab({ proposal: unlinkedProposal(status) });
    await flushPromises();
    const review = buttonByName(wrapper, 'Revisar cliente, proyecto y documentos');

    expect(review.element.disabled).toBe(false);
    await review.trigger('click');
    expect(wrapper.emitted('review')).toEqual([[]]);
    expect(mockGetRequest).toHaveBeenCalledTimes(0);
    expect(mockCreateRequest).toHaveBeenCalledTimes(0);
    wrapper.unmount();
  });

  // Falla si una propuesta cuyo proyecto fue eliminado se muestra como «Sin proyecto vinculado» o reabre su cliente.
  it('names the deleted project of a retained deliverable and keeps the owner locked', async () => {
    const wrapper = mountTab({ proposal: { ...linkedProposal, linked_project: { id: null, name: 'Plataforma deportiva fase 1', retained: true } } });
    await flushPromises();

    expect(wrapper.get('[data-testid="proposal-linked-project"]').text()).toBe('Plataforma deportiva fase 1 — proyecto eliminado');
    expect(wrapper.get('[data-testid="proposal-retained-project-note"]').text()).toContain('proyecto eliminado');
    expect(wrapper.get('[data-testid="proposal-edit-client-autocomplete"]').element.disabled).toBe(true);
    wrapper.unmount();
  });

  // Falla si trasladar una fase vencida a un hosting activo no pide una decisión explícita antes de cobrarla.
  it('asks for a hosting decision and previews again with the chosen start date', async () => {
    const impact = {
      source_project: { id: null, name: 'Plataforma deportiva fase 1', retained: true }, target_project: { id: 16, name: 'Molinete' },
      deliverable_ids: [29], phase_ids: [4], approval_file_ids: [], impact_hash: 'c'.repeat(64),
      blockers: [{ code: 'pending_hosting_start', message: 'El destino tiene hosting activo.' }],
    };
    mockGetRequest.mockImplementation(async (url) => (url.includes('project-reassignment')
      ? { data: impact }
      : { data: { results: [{ id: 16, name: 'Molinete', status: 'active', client: { profile_id: 61 } }] } }));
    const wrapper = mountTab({ proposal: { ...linkedProposal, linked_project: { id: null, name: 'Plataforma deportiva fase 1', retained: true } } });
    await flushPromises();
    await wrapper.get('[data-testid="proposal-reassignment-project"]').setValue('16');
    await wrapper.get('[data-testid="proposal-reassignment-reason"]').setValue('Unificar Molinete');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="proposal-reassignment-impact"]').text()).toContain('Plataforma deportiva fase 1 (proyecto eliminado) → Molinete');
    expect(wrapper.get('[data-testid="proposal-reassignment-hosting"]').text()).toContain('decide cuándo empieza a cobrarse');
    await wrapper.get('[data-testid="proposal-reassignment-hosting-date"]').setValue('2026-12-01');
    await wrapper.get('[data-testid="proposal-reassignment-preview"]').trigger('click');
    await flushPromises();
    expect(mockGetRequest).toHaveBeenLastCalledWith('proposals/117/project-reassignment/', {
      params: { target_project_id: 16, hosting_start_date: '2026-12-01' },
    });
    wrapper.unmount();
  });
});
