import { saveErrorNotice } from '~/utils/saveErrorNotice';

const TEXTS = { rejected: 'No se pudo crear el post.', unknown: 'No sabemos si quedó creado.' };

describe('saveErrorNotice', () => {
  // Falla si el aviso vuelve a culpar a los campos sin decir cuáles.
  it('names every rejected field as the form does, each one with its reason', () => {
    const errors = {
      title_es: ['Ensure this field has no more than 255 characters.'],
      slug: ['Blog Post with this slug already exists.'],
    };

    expect(saveErrorNotice(errors, TEXTS, { title_es: 'título (ES)', slug: 'slug' })).toBe(
      'No se pudo crear el post. En «título (ES)»: Ensure this field has no more than 255 characters. '
      + 'En «slug»: Blog Post with this slug already exists.',
    );
  });

  // Falla si el motivo de una fuente mal escrita, que viene anidado, se pierde.
  it('finds the reason of one item of a list, and falls back to the name of the API', () => {
    const errors = { sources: { 0: ['Expected a dictionary of items but got type "str".'] } };

    expect(saveErrorNotice(errors, TEXTS)).toBe(
      'No se pudo crear el post. En «sources»: Expected a dictionary of items but got type "str".',
    );
  });

  // Falla si un rechazo de todo el pedido se muestra como si «detail» fuera un campo.
  it('does not name a field when the reason is about the whole request', () => {
    expect(saveErrorNotice({ detail: 'You do not have permission to perform this action.' }, TEXTS)).toBe(
      'No se pudo crear el post. You do not have permission to perform this action.',
    );
  });

  // Falla si, cuando nadie contestó, el aviso dice que no se creó: repetirlo deja 2.
  it.each([[undefined], [null], ['']])('says that nobody knows when the body of the error is %p', (errors) => {
    expect(saveErrorNotice(errors, TEXTS)).toBe('No sabemos si quedó creado.');
  });

  // Falla si, al editar, el aviso no dice que lo escrito sigue ahí y que alcanza con guardar otra vez.
  it('asks to save again what already exists', () => {
    expect(saveErrorNotice(null, { rejected: 'No se pudo guardar el proyecto.' })).toBe(
      'No llegó la respuesta del servidor y no sabemos si los cambios se guardaron. Siguen en esta pantalla: vuelve a guardar.',
    );
  });
});
