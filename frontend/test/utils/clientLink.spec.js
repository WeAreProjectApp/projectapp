import { clientLinkNotice, isLinkShared } from '~/utils/clientLink';

const LONG_NAME = Array(14).fill('Consorcio').join(' ');
const ITS_LINK = `${Array(11).fill('consorcio').join('-')}-conso-2`;

describe('clientLinkNotice', () => {
  // Falla si el cliente nuevo recibe un enlace con el nombre del anterior y el equipo no se entera.
  it.each([
    ['by itself', 'ana-vega', 'Ana Vega'],
    ['before the random letters of a new one', 'ana-vega-kdtrmwbz', 'Ana Vega'],
    ['inside the pattern of the team, with a number', 'propuesta-ana-vega-2', 'Ana Vega'],
    ['without the dots and accents of the name', 'pena-cia-sas', 'Peña & Cía. S.A.S.'],
    ['cut, because the name is very long', ITS_LINK, LONG_NAME],
  ])('says whose name the link still carries: %s', (_label, slug, previousName) => {
    expect(clientLinkNotice({ slug, client_name: 'Beto Ruiz' }, previousName)).toEqual({
      title: `El enlace sigue a nombre de «${previousName}».`,
      detail: 'Alguien ya puede tenerlo, por eso no cambió solo. Si el nuevo cliente no debe ver ese nombre, '
        + 'cámbialo en la «URL personalizada» de la propuesta o del diagnóstico y comparte el enlace nuevo: el anterior deja de abrir.',
    });
  });

  // Falla si el aviso sale cuando no hay nada que corregir y el equipo aprende a ignorarlo.
  it.each([
    ['was made again for the new client', { slug: 'beto-ruiz', client_name: 'Beto Ruiz' }, 'Ana Vega'],
    ['names the new client, called almost the same', { slug: 'ana-vega', client_name: 'Ana Vega' }, 'Ana'],
    ['was written by hand', { slug: 'tienda-navidad', client_name: 'Beto Ruiz' }, 'Ana Vega'],
    ['only looks like the previous name', { slug: 'mariana-vega', client_name: 'Beto Ruiz' }, 'Ana Vega'],
    ['did not come in the answer', { client_name: 'Beto Ruiz' }, 'Ana Vega'],
  ])('stays quiet when the link %s', (_label, record, previousName) => {
    // quality: allow-negation-only (null is the answer of a pure function when there is nothing to say)
    expect(clientLinkNotice(record, previousName)).toBeNull();
  });

  // Falla si una propuesta que no tenía nombre de cliente rompe el guardado que acaba de salir bien.
  it.each([[''], [null], [undefined]])('stays quiet when there was no previous name: %p', (previousName) => {
    // quality: allow-negation-only (null is the answer of a pure function when there is nothing to say)
    expect(clientLinkNotice({ slug: 'propuesta', client_name: 'Beto Ruiz' }, previousName)).toBeNull();
  });
});

describe('isLinkShared', () => {
  // Falla si el panel da por libre un enlace que alguien puede tener, o avisa por el de un borrador que nadie recibió.
  it.each([
    ['a draft', { status: 'draft', view_count: 0 }, false],
    ['a draft that expired', { status: 'expired', sent_at: null }, false],
    ['a proposal that was sent and expired', { status: 'expired', sent_at: '2026-12-01T15:00:00Z' }, true],
    ['a diagnostic that was sent and expired', { status: 'expired', initial_sent_at: '2026-12-01T15:00:00Z' }, true],
    ['one that somebody opened', { status: 'expired', view_count: 1 }, true],
    ['one taken out of draft by hand', { status: 'negotiating', view_count: 0 }, true],
  ])('tells whether somebody may have the link of %s', (_label, record, shared) => {
    expect(isLinkShared(record)).toBe(shared);
  });
});
