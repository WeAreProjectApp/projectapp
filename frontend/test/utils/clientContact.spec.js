import { clientContactFields, sendableEmail } from '~/utils/clientContact';

describe('clientContactFields', () => {
  it('takes the contact data of the client', () => {
    // Falla si un dato que el cliente sí tiene no llega al formulario.
    expect(clientContactFields({
      name: 'Ana Pérez', email: 'ana@acme.co', phone: '3001112233', company: 'Acme SAS', is_email_placeholder: false,
    })).toEqual({
      client_name: 'Ana Pérez', client_email: 'ana@acme.co', client_phone: '3001112233', client_company: 'Acme SAS',
    });
  });

  it('leaves blank what the client lacks, including a made-up address', () => {
    // Falla si un dato ausente deja en pie el del cliente anterior, o si se muestra el correo provisional.
    expect(clientContactFields({
      name: 'Beto Ruiz', email: 'cliente_9@temp.example.com', phone: null, is_email_placeholder: true,
    })).toEqual({
      client_name: 'Beto Ruiz', client_email: '', client_phone: '', client_company: '',
    });
  });

  it('leaves everything blank when the client is removed', () => {
    // Falla si al quitar al cliente sus datos siguen en el formulario.
    expect(clientContactFields(null)).toEqual({
      client_name: '', client_email: '', client_phone: '', client_company: '',
    });
  });
});

describe('sendableEmail', () => {
  it.each([
    ['ana@acme.co', 'ana@acme.co'],
    ['cliente_9@temp.example.com', ''],
    [null, ''],
  ])('reads %s as «%s»', (email, shown) => {
    // Falla si se esconde una dirección a la que se escribe, o si se muestra la provisional que nadie lee.
    expect(sendableEmail(email)).toBe(shown);
  });
});
