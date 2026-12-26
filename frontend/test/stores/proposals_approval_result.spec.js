import { createPinia, setActivePinia } from 'pinia';
import { useProposalStore } from '../../stores/proposals';
import { getProposalNextAction } from '../../utils/proposalNextAction';
import { create_request, get_request } from '../../stores/services/request_http';

jest.mock('../../stores/services/request_http', () => ({create_request:jest.fn(),get_request:jest.fn(),put_request:jest.fn(),patch_request:jest.fn(),delete_request:jest.fn()}));
const createProposal = () => ({id:91,title:'Propuesta revisada',status:'negotiating',available_transitions:['accepted','rejected'],platform_onboarding_completed_at:null,project_review_required:true,sections:[{id:1,section_type:'technical_document',content_json:{epics:[]}}]});

describe('Approval result synchronization', () => {
  beforeEach(() => {jest.clearAllMocks();setActivePinia(createPinia());});
  it('offers project completion immediately after a successful approval', async () => {
    const store = useProposalStore();
    store.currentProposal = createProposal();
    store.proposals = [createProposal()];
    const completed = {id:91,status:'accepted',platform_onboarding_status:'completed',platform_onboarding_completed_at:'2026-10-02T01:00:00Z',available_transitions:['finished'],project_review_required:false,linked_project:{id:41,name:'Proyecto vinculado',client_profile_id:7}};
    create_request.mockResolvedValue({data:{action:'confirm',proposal:completed}});

    const result = await store.submitApproval(91,{action:'confirm',request_id:'request-91',source_hash:'source'});

    expect(result.success).toBe(true);
    expect(store.currentProposal).toMatchObject(completed);
    expect(store.proposals[0]).toMatchObject(completed);
    expect(store.currentProposal.sections).toHaveLength(1);
    expect(getProposalNextAction(store.currentProposal)).toMatchObject({key:'finish',label:'Marcar como finalizada'});
    expect(create_request).toHaveBeenCalledTimes(1);
    expect(get_request).not.toHaveBeenCalled();
  });

  it('replaces the old client with the persisted approval client', async () => {
    const store = useProposalStore();
    store.currentProposal = { ...createProposal(), client: { id: 12, name: 'Cliente anterior' } };
    store.proposals = [{ ...store.currentProposal }];
    const client = { profile_id: 27, name: 'Cliente confirmado', email: 'nuevo@example.com', phone: '', company: 'Nueva empresa', is_email_placeholder: false };
    create_request.mockResolvedValue({ data: {
      action: 'confirm', source_hash: 'confirmed-source', draft_client: client,
      client: { profile_id: 12, name: 'Cliente congelado' },
      proposal: { id: 91, status: 'accepted', linked_project: { id: 45 } },
    } });

    await store.submitApproval(91, { action: 'confirm' });

    expect(store.currentProposal).toMatchObject({
      client: { id: 27, name: client.name, email: client.email, phone: '', company: client.company },
      client_name: client.name, client_email: client.email, client_phone: '', proposal_source_hash: 'confirmed-source',
    });
    expect(store.proposals[0].client.id).toBe(27);
    expect(create_request).toHaveBeenCalledTimes(1);
    expect(get_request).not.toHaveBeenCalled();
  });

  it('clears obsolete contact values when the approved client has empty fields', async () => {
    const store = useProposalStore();
    store.currentProposal = { ...createProposal(), client_phone: '3001234567', client_email: 'anterior@example.com' };
    create_request.mockResolvedValue({ data: {
      action: 'confirm', draft_client: { profile_id: 27, name: 'Cliente sin contacto', email: '', phone: '', company: '' },
      proposal: { id: 91, status: 'accepted' },
    } });

    await store.submitApproval(91, { action: 'confirm' });

    expect(store.currentProposal).toMatchObject({ client_email: '', client_phone: '', client: { company: '' } });
  });

  // Falla si, hasta recargar, la propuesta queda con el correo inventado de la ficha y no con la dirección a la que escribe.
  it('keeps the address of the proposal when its approved client has no email', async () => {
    const store = useProposalStore();
    const client = { id: 27, name: 'Ana Pérez', email: 'cliente_27@temp.example.com', phone: '', company: '', is_email_placeholder: true };
    store.currentProposal = { ...createProposal(), client, client_email: 'ana@example.com' };
    store.proposals = [{ ...store.currentProposal }];
    create_request.mockResolvedValue({ data: {
      action: 'confirm', draft_client: { ...client, profile_id: 27 },
      proposal: { id: 91, status: 'accepted', client_email: 'ana@example.com' },
    } });

    await store.submitApproval(91, { action: 'confirm' });

    expect(store.currentProposal).toMatchObject({ status: 'accepted', client, client_email: 'ana@example.com' });
    expect(store.proposals[0].client_email).toBe('ana@example.com');
  });

  // Falla si, hasta recargar, la propuesta dice que todavía le escribe al cliente anterior, o que lo saluda a él.
  it('lets go of the address and the greeting of the previous client', async () => {
    const store = useProposalStore();
    const greeting = { id: 9, section_type: 'greeting', content_json: { clientName: 'Acme', inspirationalQuote: 'Crear juntos' } };
    store.currentProposal = {
      ...createProposal(), client: { id: 12, name: 'Acme' }, client_email: 'compras@example.com', sections: [greeting],
    };
    store.proposals = [{ id: 91, client_name: 'Acme', client_email: 'compras@example.com' }];
    create_request.mockResolvedValue({ data: {
      action: 'confirm', greeting_client_name: 'Beto Gil',
      draft_client: { profile_id: 27, name: 'Beto Gil', email: 'cliente_27@temp.example.com', phone: '', company: '', is_email_placeholder: true },
      proposal: { id: 91, status: 'accepted', client_email: '' },
    } });

    await store.submitApproval(91, { action: 'confirm' });

    expect(store.currentProposal.client_email).toBe('');
    expect(store.currentProposal.sections).toEqual([
      { ...greeting, content_json: { clientName: 'Beto Gil', inspirationalQuote: 'Crear juntos' } },
    ]);
    expect(store.proposals[0]).toMatchObject({ client_name: 'Beto Gil', client_email: '' });
  });

  it('keeps the current client when a historical review is deferred', async () => {
    const store = useProposalStore();
    store.currentProposal = { ...createProposal(), client: { id: 12, name: 'Cliente actual' } };
    create_request.mockResolvedValue({ data: {
      action: 'defer', draft_client: { profile_id: 27, name: 'Borrador' },
      proposal: { id: 91, status: 'accepted' },
    } });

    await store.submitApproval(91, { action: 'defer' });

    expect(store.currentProposal.client).toEqual({ id: 12, name: 'Cliente actual' });
  });
});
