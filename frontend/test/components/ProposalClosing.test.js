import { mount } from '@vue/test-utils';
import BaseRichTextContent from '../../components/base/BaseRichTextContent.vue';

jest.mock('../../composables/useSectionAnimations', () => ({
  useSectionAnimations: jest.fn(),
}));

jest.mock('canvas-confetti', () => jest.fn());

global.useProposalStore = jest.fn(() => ({
  respondToProposal: jest.fn().mockResolvedValue({ success: true }),
  commentOnProposal: jest.fn().mockResolvedValue({ success: true }),
  scheduleFollowup: jest.fn().mockResolvedValue({ success: true }),
}));

import ProposalClosing from '../../components/BusinessProposal/ProposalClosing.vue';

const sentProposal = {
  uuid: 'test-uuid-123',
  status: 'sent',
  title: 'Test Proposal',
  total_investment: 1490000,
  currency: 'COP',
};

function mountProposalClosing(props = {}) {
  return mount(ProposalClosing, {
    props: { proposal: sentProposal, ...props },
    global: {
      components: { BaseRichTextContent },
      stubs: {
        Teleport: { template: '<div><slot /></div>' },
        Transition: true,
      },
    },
  });
}

describe('ProposalClosing', () => {
  // Falla si vuelve a ofrecerse una aceptación pública que evita la revisión interna.
  it('offers negotiation without public acceptance', () => {
    const wrapper = mountProposalClosing();

    expect(wrapper.findAll('button').map(button => button.text())).toContain('Necesito ajustes');
    expect(wrapper.findAll('button').map(button => button.text())).not.toContain('Acepto la propuesta');
    expect(wrapper.findAll('textarea').map(input => input.attributes('placeholder'))).not.toContain('Ej: Acepto, pero necesito que se incluya X...');
  });

  it('renders the validity notice when validityMessage is provided', () => {
    const wrapper = mountProposalClosing({ validityMessage: 'Esta propuesta es válida por 30 días.' });

    expect(wrapper.text()).toContain('Esta propuesta es válida por 30 días.');
  });

  it('prefers the server-computed validity_text over validityMessage', () => {
    const wrapper = mountProposalClosing({
      proposal: {
        ...sentProposal,
        validity_text:
          'Esta propuesta tiene una vigencia de 21 días calendario a partir '
          + 'de su fecha de envío (válida hasta el 6 de agosto de 2026).',
      },
      validityMessage: 'mensaje legacy que no debe mostrarse',
    });

    const text = wrapper.text();
    expect(text).toContain('vigencia de 21 días calendario');
    expect(text).toContain('válida hasta el 6 de agosto de 2026');
    expect(text).not.toContain('mensaje legacy');
  });

  it('renders the thank you message when provided', () => {
    const wrapper = mountProposalClosing({ thankYouMessage: '¡Gracias por revisar nuestra propuesta!' });

    expect(wrapper.text()).toContain('¡Gracias por revisar nuestra propuesta!');
  });

  // Falla si una propuesta ya aprobada vuelve a ofrecer acciones de respuesta pública.
  it('shows the approved notice instead of response actions', () => {
    const wrapper = mountProposalClosing({ proposal: { ...sentProposal, status: 'accepted' } });

    expect(wrapper.text()).toContain('¡Propuesta aceptada!');
    expect(wrapper.findAll('button').map(button => button.text())).not.toContain('Necesito ajustes');
    expect(wrapper.findAll('button').map(button => button.text())).not.toContain('No es el momento');
  });

  // Falla si el panel de una propuesta aceptada vuelve a prometer en cuánto tiempo será la llamada de inicio.
  test.each([
    ['es', 'Tu Project Manager te contactará para coordinar el inicio.'],
    ['en', 'Your Project Manager will contact you to schedule the start.'],
  ])('announces the kickoff call in %s without a deadline', (language, kickoffText) => {
    const wrapper = mountProposalClosing({
      language,
      proposal: { ...sentProposal, status: 'accepted' },
    });

    expect(wrapper.findAll('p').map(paragraph => paragraph.text())).toContain(kickoffText);
    expect(wrapper.text()).not.toMatch(/\d+\s*(?:h|horas?|hours?|d[ií]as?|days?)\b/i);
  });

  it('renders the ready message in the final panel', () => {
    const wrapper = mountProposalClosing({ ctaMessage: 'Podemos activar el kickoff.' });

    const readyBlock = wrapper.find('[data-testid="proposal-ready-contact"]');
    expect(readyBlock.text()).toContain('¿Listo para comenzar?');
    expect(readyBlock.text()).toContain('Podemos activar el kickoff.');
  });

  it('renders the configured primary CTA', () => {
    const wrapper = mountProposalClosing({
      primaryCTA: { text: 'Escribir por WhatsApp', link: 'https://wa.me/123' },
    });

    expect(wrapper.find('a[href="https://wa.me/123"]').text()).toBe('Escribir por WhatsApp');
  });

  it('renders the configured contact methods', () => {
    const wrapper = mountProposalClosing({
      contactMethods: [{ icon: '✉️', title: 'Email', value: 'team@projectapp.co', link: 'mailto:team@projectapp.co' }],
    });

    expect(wrapper.find('a[href="mailto:team@projectapp.co"]').text()).toContain('team@projectapp.co');
  });

  it('shows IVA on the closing total', () => {
    const wrapper = mountProposalClosing({
      paymentOptions: [
        { label: '40% al inicio', description: '$112.000.000 COP' },
      ],
    });

    expect(wrapper.text()).toMatch(/\$1\.490\.000\s*COP\s*\+ IVA/);
  });

  test.each([
    ['the supplied agreed investment', 2750000, /\$2\.750\.000\s*COP\s*\+ IVA/],
    ['the proposal investment when no agreed total is supplied', null, /\$1\.490\.000\s*COP\s*\+ IVA/],
  ])('shows %s in the closing payment total', (_source, investmentTotal, expectedTotal) => {
    // Falla si el cierre deja vacío el total acordado o vuelve a mostrar un cálculo retirado.
    const wrapper = mountProposalClosing({
      investmentTotal,
      paymentOptions: [{ label: '40% al inicio', description: '$1.100.000 COP + IVA' }],
    });

    expect(wrapper.text()).toMatch(expectedTotal);
  });

  it('shows IVA on every 40/30/30 payment', () => {
    const wrapper = mountProposalClosing({
      paymentOptions: [
        { label: '40% al inicio', description: '$112.000.000 COP' },
        { label: '30% al aprobar QA', description: '$84.000.000 COP + IVA' },
        { label: '30% al desplegar', description: '$84.000.000 COP' },
      ],
    });

    const text = wrapper.text();
    expect(text).toContain('$112.000.000 COP + IVA');
    expect(text.match(/\$84\.000\.000 COP \+ IVA/g)).toHaveLength(2);
  });
});

// ── Modal flows (additions) ──────────────────────────────────────────────────

async function flushPromises() {
  await Promise.resolve();
  await Promise.resolve();
}

const mockProposalActions = {
  respondToProposal: jest.fn(),
  commentOnProposal: jest.fn(),
  scheduleFollowup: jest.fn(),
};

describe('ProposalClosing modal flows', () => {
  beforeEach(() => {
    mockProposalActions.respondToProposal.mockReset().mockResolvedValue({ success: true });
    mockProposalActions.commentOnProposal.mockReset().mockResolvedValue({ success: true });
    mockProposalActions.scheduleFollowup.mockReset().mockResolvedValue({ success: true });
    global.useProposalStore = jest.fn(() => mockProposalActions);
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.runOnlyPendingTimers();
    jest.useRealTimers();
  });

  // ── Negotiate modal ───────────────────────────────────────────────────────

  it('opens the negotiate modal when the Necesito ajustes button is clicked', async () => {
    const wrapper = mountProposalClosing();
    await wrapper.findAll('button').find(b => b.text().includes('Necesito ajustes')).trigger('click');

    expect(wrapper.text()).toContain('negociemos alcance');
  });

  it('calls respondToProposal with negotiating when the negotiate form is submitted', async () => {
    const wrapper = mountProposalClosing();
    await wrapper.findAll('button').find(b => b.text().includes('Necesito ajustes')).trigger('click');

    await wrapper.find('textarea').setValue('Quiero reducir el alcance');
    const submitBtn = wrapper.findAll('button').find(b => b.text().includes('Enviar solicitud'));
    await submitBtn.trigger('click');
    await flushPromises();

    expect(mockProposalActions.respondToProposal).toHaveBeenCalledWith(
      sentProposal.uuid,
      'negotiating',
      { comment: 'Quiero reducir el alcance' }
    );
  });

  // ── Comment modal ─────────────────────────────────────────────────────────

  it('opens the comment modal when the Tengo comentarios button is clicked', async () => {
    const wrapper = mountProposalClosing();
    await wrapper.findAll('button').find(b => b.text().includes('Tengo comentarios')).trigger('click');

    expect(wrapper.text()).toContain('Enviar mensaje');
  });

  it('calls commentOnProposal when the comment is submitted', async () => {
    const wrapper = mountProposalClosing();
    await wrapper.findAll('button').find(b => b.text().includes('Tengo comentarios')).trigger('click');

    const textareas = wrapper.findAll('textarea');
    await textareas[textareas.length - 1].setValue('Tengo una duda sobre el alcance');
    const sendBtn = wrapper.findAll('button').find(b => b.text() === 'Enviar mensaje');
    await sendBtn.trigger('click');
    await flushPromises();

    expect(mockProposalActions.commentOnProposal).toHaveBeenCalledWith(
      sentProposal.uuid,
      'Tengo una duda sobre el alcance',
    );
  });

  // ── Reject modal ──────────────────────────────────────────────────────────

  it('opens the reject modal when the No es el momento button is clicked', async () => {
    const wrapper = mountProposalClosing();
    await wrapper.findAll('button').find(b => b.text().includes('No es el momento')).trigger('click');

    expect(wrapper.text()).toContain('Lamentamos que no sea el momento');
  });

  it('calls respondToProposal with rejected when the reject form is confirmed', async () => {
    const wrapper = mountProposalClosing();
    await wrapper.findAll('button').find(b => b.text().includes('No es el momento')).trigger('click');

    await wrapper.findAll('button').find(b => b.text() === 'Confirmar rechazo').trigger('click');
    await flushPromises();

    expect(mockProposalActions.respondToProposal).toHaveBeenCalledWith(
      sentProposal.uuid,
      'rejected',
      { reason: '', comment: '' }
    );
  });

  // ── An answer that does not get through ──────────────────────────────────────

  const NOT_REGISTERED = 'No pudimos registrar tu respuesta. Por favor inténtalo nuevamente.';
  const press = (wrapper, label) => wrapper.findAll('button').find(b => b.text().includes(label)).trigger('click');

  // Bug caught: a comment that never arrived is announced as sent, and what the client wrote is gone.
  it('keeps the comment and says it was not registered when it does not get through', async () => {
    mockProposalActions.commentOnProposal.mockResolvedValue({ success: false });
    const wrapper = mountProposalClosing();
    await press(wrapper, 'Tengo comentarios');
    await wrapper.find('textarea').setValue('Tengo una duda sobre el alcance');

    await press(wrapper, 'Enviar mensaje');
    await flushPromises();

    expect(wrapper.find('[role="alert"]').text()).toBe(NOT_REGISTERED);
    expect(wrapper.find('textarea').element.value).toBe('Tengo una duda sobre el alcance');
    expect(wrapper.text()).not.toContain('Mensaje enviado');
  });

  // Bug caught: a second comment fails and the page behind still announces the first one as sent.
  it('stops announcing a comment as sent when the next one does not get through', async () => {
    mockProposalActions.commentOnProposal
      .mockResolvedValueOnce({ success: true })
      .mockResolvedValueOnce({ success: false });
    const wrapper = mountProposalClosing();
    const comment = async (text) => {
      await press(wrapper, 'Tengo comentarios');
      await wrapper.find('textarea').setValue(text);
      await press(wrapper, 'Enviar mensaje');
      await flushPromises();
    };
    await comment('Primera duda');
    expect(wrapper.text()).toContain('Mensaje enviado');

    await comment('Segunda duda');

    expect(wrapper.text()).not.toContain('Mensaje enviado');
    expect(wrapper.find('textarea').element.value).toBe('Segunda duda');
  });

  // Bug caught: the client presses send, nothing happens, and nothing says that the answer was not registered.
  it.each([
    ['an adjustment', 'Necesito ajustes', 'Enviar solicitud'],
    ['a rejection', 'No es el momento', 'Confirmar rechazo'],
  ])('says that %s was not registered when it does not get through', async (_answer, opens, confirms) => {
    mockProposalActions.respondToProposal.mockResolvedValue({ success: false });
    const wrapper = mountProposalClosing();
    await press(wrapper, opens);
    await wrapper.find('textarea').setValue('Quiero reducir el alcance');

    await press(wrapper, confirms);
    await flushPromises();

    expect(wrapper.find('[role="alert"]').text()).toBe(NOT_REGISTERED);
    expect(wrapper.find('textarea').element.value).toBe('Quiero reducir el alcance');
  });

  // Bug caught: "we'll remind you in 3 months" is promised with no reminder scheduled.
  it('keeps the reminder on offer when it could not be scheduled', async () => {
    mockProposalActions.scheduleFollowup.mockResolvedValue({ success: false });
    const wrapper = mountProposalClosing();
    await press(wrapper, 'No es el momento');
    await wrapper.find('select').setValue('No es el momento');
    await press(wrapper, 'Confirmar rechazo');
    await flushPromises();

    await press(wrapper, 'Recordármelo en 3 meses');
    await flushPromises();

    expect(wrapper.find('[role="alert"]').text()).toBe(NOT_REGISTERED);
    expect(wrapper.text()).toContain('Recordármelo en 3 meses');
    expect(wrapper.text()).not.toContain('Listo, te recordaremos en 3 meses.');
  });

  // ── Payment milestones ────────────────────────────────────────────────────

  it('renders payment milestones when proposal has payment_options with milestones', () => {
    const wrapper = mountProposalClosing({
      proposal: {
        ...sentProposal,
        payment_options: {
          milestones: [
            { label: 'Pago inicial', amount: '$500.000' },
            { label: 'Entrega final', amount: '$990.000' },
          ],
        },
      },
    });

    expect(wrapper.text()).toContain('Pago inicial');
    expect(wrapper.text()).toContain('Entrega final');
  });

  it('adds IVA to payment milestone amounts', () => {
    const wrapper = mountProposalClosing({
      proposal: {
        ...sentProposal,
        payment_options: {
          milestones: [
            { label: 'Pago inicial', amount: '$500.000' },
            { label: 'Entrega final', amount: '$990.000' },
          ],
        },
      },
    });

    expect(wrapper.text()).toContain('$500.000 + IVA');
    expect(wrapper.text()).toContain('$990.000 + IVA');
  });

  // ── WhatsApp link ─────────────────────────────────────────────────────────

  it('renders the WhatsApp link when whatsappLink prop is provided', () => {
    const wrapper = mountProposalClosing({ whatsappLink: 'https://wa.me/123?text=hello' });

    const link = wrapper.find('a[href="https://wa.me/123?text=hello"]');
    expect(link.attributes('href')).toBe('https://wa.me/123?text=hello');
  });
});
