import { normalizeName } from '~/utils/clientMatch';

/**
 * Notice for a proposal that went to another client while its greeting names
 * someone else. The server moves the name it had put there itself; what is left
 * is a text somebody wrote, and only they know if it still applies.
 *
 * @param {object|null} proposal Proposal detail, as the server answered it.
 * @returns {{ title: string, detail: string }|null}
 */
export function greetingNotice(proposal) {
  const greeting = proposal?.sections?.find((section) => section.section_type === 'greeting');
  const written = String(greeting?.content_json?.clientName ?? '').trim();
  if (!written || normalizeName(written) === normalizeName(proposal.client_name)) return null;
  return {
    title: `El saludo sigue a nombre de «${written}».`,
    detail: 'El cliente lo ve en la página y en el PDF. Si ya no corresponde, cámbialo en la sección del saludo.',
  };
}
