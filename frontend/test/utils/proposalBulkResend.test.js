import { bulkResendNotice } from '../../utils/proposalBulkResend';

const stayed = (title, detail = 'Falta el correo del cliente.') => ({ id: 1, title, detail });

describe('bulkResendNotice', () => {
  // Bug caught: an email that failed is announced as sent, and nobody writes to that client again.
  it('names the proposals that stayed, with the reason, until the notice is closed', () => {
    const notice = bulkResendNotice({ affected: 2, not_sent: [stayed('Portal Acme')] });

    expect(notice).toEqual({
      type: 'warning',
      title: 'Propuestas re-enviadas: 2 de 3',
      detail: '«Portal Acme»: Falta el correo del cliente.',
      duration: 0,
    });
  });

  // Bug caught: with a big selection the notice hides that there are more than the three it names.
  it('names three and counts the rest', () => {
    const { detail } = bulkResendNotice({
      affected: 0, not_sent: ['A', 'B', 'C', 'D', 'E'].map((title) => stayed(title, 'Sin correo.')),
    });

    expect(detail).toBe('«A»: Sin correo. «B»: Sin correo. «C»: Sin correo. Y 2 más.');
  });

  // Bug caught: a resend that went well ends in silence, and the team repeats it.
  it.each([
    [1, 'Propuesta re-enviada al cliente'],
    [4, 'Propuestas re-enviadas: 4'],
  ])('confirms a resend of %i that left complete', (affected, title) => {
    expect(bulkResendNotice({ affected, not_sent: [] })).toEqual({ type: 'success', title });
  });
});
