import { toSlug } from '~/utils/slugify';

// The server cuts the link of a very long name, so only its beginning is compared.
const NAME_START = 60;

/** Whether a link carries a name, written as the server does: «Acme S.A.S.» is «acme-sas». */
function carriesName(link, name) {
  const written = toSlug(String(name ?? '').normalize('NFKD').replace(/[^\w\s-]/g, ''));
  if (!written) return false;
  if (written.length > NAME_START) return `-${link}`.includes(`-${written.slice(0, NAME_START)}`);
  return `-${link}-`.includes(`-${written}-`);
}

/** Whether somebody may have the link of a proposal or a diagnostic. Same rule as the server. */
export function isLinkShared(record) {
  const sentAt = record?.sent_at || record?.initial_sent_at;
  return Boolean(sentAt || record?.view_count || !['draft', 'expired'].includes(record?.status));
}

/**
 * Notice for a proposal or a diagnostic that went to another client while its
 * link names the one before. The server makes the link again while nobody has
 * it. One that left keeps working, and only the team knows if it still applies.
 *
 * @param {object|null} record Detail of the proposal or the diagnostic, as the server answered it.
 * @param {string} previousName Name of the client it had before.
 * @returns {{ title: string, detail: string }|null}
 */
export function clientLinkNotice(record, previousName) {
  const link = record?.slug ?? '';
  if (!carriesName(link, previousName) || carriesName(link, record.client_name)) return null;
  return {
    title: `El enlace sigue a nombre de «${previousName}».`,
    detail: 'Alguien ya puede tenerlo, por eso no cambió solo. Si el nuevo cliente no debe ver ese nombre, '
      + 'cámbialo en la «URL personalizada» de la propuesta o del diagnóstico y comparte el enlace nuevo: el anterior deja de abrir.',
  };
}
