import { contractSignerNotice } from '~/utils/contractSigner';

describe('contractSignerNotice', () => {
  // Falla si alguien cambia el cliente sin saber que el contrato pierde a quien firma, o dónde quedó.
  it('says that the contract data will be asked again, and where it stays', () => {
    expect(contractSignerNotice('ask_again')).toBe(
      'Se van a pedir de nuevo los datos del contrato: el nombre, la cédula y el correo de quien firma son del cliente anterior. Quedan en el Historial de la propuesta.',
    );
  });

  // Falla si un contrato firmado o enviado se anuncia como si fuera a perder sus datos.
  it('says that a signed or sent contract keeps them', () => {
    expect(contractSignerNotice('kept')).toBe(
      'El contrato ya se firmó o se envió, así que conserva los datos de quien firma. Revísalos en Documentos antes de generar otro.',
    );
  });

  // Falla si el aviso sale cuando no hay nada que decir y el equipo aprende a ignorarlo.
  it.each([
    ['a proposal without contract data', ''],
    ['a diagnostic, which has no contract', undefined],
    ['an answer this version does not know', 'later'],
  ])('stays quiet for %s', (_label, outcome) => {
    expect(contractSignerNotice(outcome)).toBe('');
  });
});
