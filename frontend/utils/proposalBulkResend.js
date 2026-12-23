const NAMED = 3;

/**
 * The notice after a bulk resend: how many emails left and, for the rest,
 * which proposals stayed and why. With something to fix, it waits to be closed.
 */
export function bulkResendNotice({ affected = 0, not_sent: notSent = [] } = {}) {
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
