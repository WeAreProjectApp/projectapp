import { greetingNotice } from '~/utils/proposalGreeting';

function proposalGreeting(clientName) {
  return {
    client_name: 'Beto Ruiz',
    sections: [
      { section_type: 'investment', content_json: { clientName: 'Otra sección' } },
      { section_type: 'greeting', content_json: { clientName } },
    ],
  };
}

describe('greetingNotice', () => {
  // Falla si un saludo escrito a mano para otra persona pasa sin que el equipo se entere.
  it('names the person the greeting still addresses', () => {
    expect(greetingNotice(proposalGreeting('Equipo de Ana'))).toEqual({
      title: 'El saludo sigue a nombre de «Equipo de Ana».',
      detail: 'El cliente lo ve en la página y en el PDF. Si ya no corresponde, cámbialo en la sección del saludo.',
    });
  });

  // Falla si el aviso sale cuando no hay nada que corregir y el equipo aprende a ignorarlo.
  it.each([
    ['the name of the client', 'Beto Ruiz'],
    ['the same name with other accents and capitals', '  BÉTO RUIZ '],
    ['nothing, so the client is shown', ''],
    ['no name at all', undefined],
  ])('stays quiet when the greeting says %s', (_label, clientName) => {
    expect(greetingNotice(proposalGreeting(clientName))).toBeNull();
  });

  // Falla si se corrige el nombre del cliente y nadie dice que el saludo quedó con el anterior.
  it.each([
    ['a letter', 'Veto Ruiz'],
    ['only an accent', 'Béto Ruiz'],
  ])('says that the greeting keeps the name before %s was corrected', (_label, previousName) => {
    expect(greetingNotice(proposalGreeting(previousName), previousName)).toMatchObject({
      title: `El saludo sigue a nombre de «${previousName}».`,
    });
  });

  // Falla si avisa de un saludo escrito a propósito, o cuando se guardó otro dato y el nombre es el mismo.
  it('warns only about the name that was corrected', () => {
    const saved = [['Equipo de Ana', 'Veto Ruiz'], ['BETO RUIZ', 'Beto Ruiz'], ['Veto Ruiz', 'Veto Ruiz']];

    expect(saved.map(([written, previousName]) => greetingNotice(proposalGreeting(written), previousName)?.title))
      .toEqual([undefined, undefined, 'El saludo sigue a nombre de «Veto Ruiz».']);
  });

  // Falla si una propuesta sin sección de saludo rompe el guardado que acaba de salir bien.
  it('stays quiet without a greeting section', () => {
    const withoutGreeting = [{ client_name: 'Beto Ruiz', sections: [] }, { client_name: 'Beto Ruiz' }];

    expect(withoutGreeting.map((proposal) => greetingNotice(proposal))).toEqual([null, null]);
  });
});
