import { normalizeName } from '~/utils/clientMatch';

/**
 * Notice for a proposal that went to another client while its greeting names
 * someone else. The server moves the name it had put there itself; what is left
 * is a text somebody wrote, and only they know if it still applies.
 *
 * Correcting the name of the same client leaves the greeting as it was: the
 * client may have read it. Then only the name before the correction counts,
 * because any other text was already there on purpose. An accent counts too.
 *
 * @param {object|null} proposal Proposal detail, as the server answered it.
 * @param {string} [correctedName] Name the client had before it was corrected.
 * @returns {{ title: string, detail: string }|null}
 */
export function greetingNotice(proposal, correctedName) {
  const greeting = proposal?.sections?.find((section) => section.section_type === 'greeting');
  const written = String(greeting?.content_json?.clientName ?? '').trim();
  const current = String(proposal?.client_name ?? '').trim();
  const isOutdated = correctedName === undefined
    ? normalizeName(written) !== normalizeName(current)
    : String(correctedName ?? '').trim() !== current && written !== current
      && normalizeName(written) === normalizeName(correctedName);
  if (!written || !isOutdated) return null;
  return {
    title: `El saludo sigue a nombre de «${written}».`,
    detail: 'El cliente lo ve en la página y en el PDF. Si ya no corresponde, cámbialo en la sección del saludo.',
  };
}
