import { bulkResendNotice } from '../../utils/proposalBulkResend';

const stayed = (title, detail = 'Falta el correo del cliente.') => ({ id: 1, title, detail });
const answered = (affected, notSent = []) => ({ success: true, data: { affected, not_sent: notSent } });

describe('bulkResendNotice', () => {
  // Bug caught: an email that failed is announced as sent, and nobody writes to that client again.
  it('names the proposals that stayed, with the reason, until the notice is closed', () => {
    expect(bulkResendNotice(answered(2, [stayed('Portal Acme')]))).toEqual({
      type: 'warning',
      title: 'Propuestas re-enviadas: 2 de 3',
      detail: '«Portal Acme»: Falta el correo del cliente.',
      duration: 0,
    });
  });

  // Bug caught: with a big selection the notice hides that there are more than the three it names.
  it('names three and counts the rest', () => {
    const rows = ['A', 'B', 'C', 'D', 'E'].map((title) => stayed(title, 'Sin correo.'));

    const { detail } = bulkResendNotice(answered(0, rows));

    expect(detail).toBe('«A»: Sin correo. «B»: Sin correo. «C»: Sin correo. Y 2 más.');
  });

  // Bug caught: a resend that went well ends in silence, and the team repeats it.
  it.each([
    [1, 'Propuesta re-enviada al cliente'],
    [4, 'Propuestas re-enviadas: 4'],
  ])('confirms a resend of %i that left complete', (affected, title) => {
    expect(bulkResendNotice(answered(affected))).toEqual({ type: 'success', title });
  });

  // Bug caught: the server is cut halfway, the panel says «Inténtalo de nuevo», and some clients get two emails.
  it.each([null, 502])('never invites to repeat a resend that was cut (status %s)', (status) => {
    const { title, detail } = bulkResendNotice({ success: false, status, message: 'Inténtalo de nuevo.' });

    expect(title).toBe('El re-envío se cortó y algunas propuestas pudieron salir');
    expect(detail).toBe('Revisa en Emails cuáles salieron antes de re-enviar las demás.');
  });

  // Bug caught: a selection that was refused, with nothing sent, is announced as if part of it had left.
  it('leaves a refusal to the notice of the failure', () => {
    // quality: allow-negation-only (null hands the refusal over to the notice of the failure)
    expect(bulkResendNotice({ success: false, status: 400, code: 'missing_email_intro' })).toBeNull();
  });
});
