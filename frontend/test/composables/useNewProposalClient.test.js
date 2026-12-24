/**
 * Tests for the useNewProposalClient composable.
 *
 * Without client_id the server files the proposal under whoever owns
 * client_email, so what matters here is that no address outlives its client.
 */
import { useNewProposalClient } from '../../composables/useNewProposalClient';

const ANA = {
  id: 5, name: 'Ana Vega', email: 'ana@vega.co', phone: '+57 300 111', company: 'Vega SAS',
};

function emptyForm(overrides = {}) {
  return {
    title: 'Propuesta',
    client_id: null,
    client_name: '',
    client_email: '',
    client_phone: '',
    client_company: '',
    ...overrides,
  };
}

describe('useNewProposalClient', () => {
  it('fills the form with the picked client', () => {
    const form = emptyForm();

    useNewProposalClient(form).pickClient(ANA);

    expect(form).toEqual({
      title: 'Propuesta',
      client_id: 5,
      client_name: 'Ana Vega',
      client_email: 'ana@vega.co',
      client_phone: '+57 300 111',
      client_company: 'Vega SAS',
    });
  });

  it('never shows a generated address as the client email', () => {
    const form = emptyForm({ client_email: 'escrito@antes.co' });

    useNewProposalClient(form).pickClient({
      ...ANA, email: 'cliente_5@temp.example.com', is_email_placeholder: true,
    });

    expect(form.client_email).toBe('');
  });

  // Would catch the new proposal being filed under the client picked before.
  it('drops the contact details of the picked client when a new one is started', () => {
    const form = emptyForm();
    const { pickClient, startNewClient } = useNewProposalClient(form);
    pickClient(ANA);

    startNewClient('Beto Gil');

    expect(form).toEqual(emptyForm({ client_name: 'Beto Gil' }));
  });

  it('gives back what the form had before the pick', () => {
    const form = emptyForm({ client_name: 'Beto Gil', client_email: 'beto@gil.co' });
    const { pickClient, startNewClient } = useNewProposalClient(form);
    pickClient(ANA);

    startNewClient('');

    expect(form).toEqual(emptyForm({ client_name: 'Beto Gil', client_email: 'beto@gil.co' }));
  });

  it('keeps an email typed over the one of the picked client', () => {
    const form = emptyForm();
    const { pickClient, startNewClient } = useNewProposalClient(form);
    pickClient(ANA);
    form.client_email = 'beto@gil.co';

    startNewClient('Beto Gil');

    expect(form.client_email).toBe('beto@gil.co');
    expect(form.client_phone).toBe('');
  });

  it('does not lend the phone of one client to the next', () => {
    const form = emptyForm();
    const { pickClient } = useNewProposalClient(form);
    pickClient(ANA);

    pickClient({ id: 9, name: 'Beto Gil', email: 'beto@gil.co', phone: '', company: '' });

    expect(form).toEqual(emptyForm({
      client_id: 9, client_name: 'Beto Gil', client_email: 'beto@gil.co',
    }));
  });

  it('takes the client and their data back when the picker is cleared', () => {
    const form = emptyForm({ client_name: 'Beto Gil' });
    const { pickClient } = useNewProposalClient(form);
    pickClient(ANA);

    pickClient(null);

    expect(form).toEqual(emptyForm({ client_name: 'Beto Gil' }));
  });

  // Would catch the email of the first JSON coming back after a second one.
  it('forgets the previous client when the JSON is about someone else', () => {
    const form = emptyForm({ client_name: 'Ana Vega', client_email: 'ana@vega.co' });
    const { pickClient, startNewClient, resetClient } = useNewProposalClient(form);
    pickClient({ id: 7, name: 'Caro Paz', email: '', phone: '', company: '' });

    resetClient('Beto Gil');
    startNewClient('');

    expect(form).toEqual(emptyForm({ client_name: 'Beto Gil' }));
  });
});
