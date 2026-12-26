const EDIT_UNKNOWN = 'No llegó la respuesta del servidor y no sabemos si los cambios se guardaron. Siguen en esta pantalla: vuelve a guardar.';

/** Keys that explain the whole request instead of one field. */
const GENERAL_KEYS = new Set(['detail', 'error', 'non_field_errors']);

/** The first text of an error. One wrong item of a list comes nested: `{ sources: { 0: ['why'] } }`. */
function firstText(value) {
  if (value && typeof value === 'object') return Object.values(value).map(firstText).find(Boolean) || '';
  return typeof value === 'string' ? value : '';
}

/**
 * What a form says when saving fails: every field that the server rejected, and why.
 *
 * Without an answer of the API (no network, a request cut halfway, an error page) nobody
 * knows whether it was saved. Blaming the fields there makes people create it twice.
 *
 * @param {Object|null|undefined} errors - Body of the error, as the stores return it.
 * @param {Object} texts
 * @param {string} texts.rejected - What could not be done.
 * @param {string} [texts.unknown] - What to do when nobody knows. By default, that of an edit.
 * @param {Object<string, string>} [labels] - How the form names each field. Without it, the name of the API.
 * @returns {string}
 */
export function saveErrorNotice(errors, { rejected, unknown = EDIT_UNKNOWN }, labels = {}) {
  if (!errors || typeof errors !== 'object') return unknown;
  const reasons = Object.entries(errors).flatMap(([field, value]) => {
    const reason = firstText(value);
    if (!reason) return [];
    return GENERAL_KEYS.has(field) ? reason : `En «${labels[field] || field}»: ${reason}`;
  });
  return [rejected, ...reasons].join(' ');
}
