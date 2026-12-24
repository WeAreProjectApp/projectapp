const NOTICES = {
  ask_again: 'Se van a pedir de nuevo los datos del contrato: el nombre, la cédula y el correo de quien firma son del cliente anterior. Quedan en el Historial de la propuesta. Después, genera el contrato de nuevo. Si tiene un texto propio, revísalo: puede nombrar al cliente anterior.',
  generate_again: 'El contrato generado es del cliente anterior: queda archivado y hay que generarlo de nuevo. Si tiene un texto propio, revísalo: puede nombrar al cliente anterior.',
  kept: 'El contrato ya se firmó o se envió, así que conserva los datos de quien firma. Revísalos en Documentos antes de generar otro.',
};

/**
 * What a change of client does to the proposal's contract and to the person who
 * signs it, to say it before it is saved. The server decides: it knows which
 * contracts were signed or sent, and answers in `contract_signer_on_client_change`.
 *
 * @param {'ask_again'|'generate_again'|'kept'|''|undefined} outcome
 * @returns {string} Empty when there is nothing to say.
 */
export function contractSignerNotice(outcome) {
  return NOTICES[outcome] || '';
}
