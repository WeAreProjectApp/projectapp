/**
 * Client-side slug helper matching Django's `slugify` semantics closely
 * enough for previews and admin-side regeneration (strip diacritics,
 * lowercase, collapse non-alphanumerics to single dashes, trim dashes,
 * apply a max length and a fallback).
 *
 * The canonical slug the server accepts is still what `django.utils.text.slugify`
 * produces; this helper is only used for UI previews and live regeneration.
 */
export function toSlug(value, { maxLength = 120, fallback = '' } = {}) {
  const raw = String(value ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, maxLength);
  return raw || fallback;
}

// The letters the server ends a new link with (SLUG_LETTERS): no vowels, no «y», no «l».
const LINK_LETTERS = 'bcdfghjkmnpqrstvwxz';
const LINK_LETTERS_LENGTH = 8;

/** Stand-in for the letters each new link draws at random: a preview does not change on every key. */
export const SAMPLE_LINK_LETTERS = 'kdtrmwbz';

/** Random letters for the end of a new link, like the ones the server draws. */
export function randomLinkLetters() {
  const numbers = crypto.getRandomValues(new Uint32Array(LINK_LETTERS_LENGTH));
  return Array.from(numbers, (number) => LINK_LETTERS[number % LINK_LETTERS.length]).join('');
}

/** A link that ends in `letters`: a very long name is cut to make room for them. */
export function toLinkWithLetters(value, letters, { maxLength = 120, fallback = '' } = {}) {
  const name = toSlug(value, { maxLength: maxLength - letters.length - 1, fallback }).replace(/-+$/, '');
  return `${name}-${letters}`;
}

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isUuid(value) {
  return UUID_REGEX.test(String(value ?? ''));
}
