const NAMED = 3;

function summary({ affected = 0, not_sent: notSent = [] } = {}) {
  if (!notSent.length) {
    return {
      type: 'success',
      title: affected === 1 ? 'Propuesta re-enviada al cliente' : `Propuestas re-enviadas: ${affected}`,
    };
  }
  const reasons = notSent.slice(0, NAMED).map(({ title, detail }) => `«${title}»: ${detail}`);
  if (notSent.length > NAMED) reasons.push(`Y ${notSent.length - NAMED} más.`);
  return {
    type: 'warning',
    title: `Propuestas re-enviadas: ${affected} de ${affected + notSent.length}`,
    detail: reasons.join(' '),
    duration: 0,
  };
}

/**
 * The notice after a bulk resend, from the store's result. It says how many
 * emails left and, for the rest, which proposals stayed and why. If the request
 * was cut halfway, part of the selection may have left: repeating it would send
 * those clients a second email. A refusal sent nothing, so it returns null.
 * With something to check, the notice waits to be closed.
 */
export function bulkResendNotice({ success, data, status } = {}) {
  if (success) return summary(data);
  if (status && status < 500) return null;
  return {
    type: 'warning',
    title: 'El re-envío se cortó y algunas propuestas pudieron salir',
    detail: 'Revisa en Emails cuáles salieron antes de re-enviar las demás.',
    duration: 0,
  };
}
