import { randomLinkLetters, toLinkWithLetters, toSlug } from '../../utils/slugify';

describe('toSlug', () => {
  it('lowercases and removes diacritics from a Spanish name', () => {
    expect(toSlug('María López')).toBe('maria-lopez');
  });

  it('collapses multiple spaces and special characters to a single dash', () => {
    expect(toSlug('Empresa   S.A.S.')).toBe('empresa-s-a-s');
  });

  it('strips leading and trailing dashes', () => {
    expect(toSlug('  --Hello--  ')).toBe('hello');
  });

  it('returns the fallback when the input normalizes to empty', () => {
    expect(toSlug('', { fallback: 'propuesta' })).toBe('propuesta');
    expect(toSlug('!!!', { fallback: 'propuesta' })).toBe('propuesta');
  });

  it('returns empty string when input is empty and no fallback is given', () => {
    expect(toSlug('')).toBe('');
  });

  it('handles null and undefined gracefully', () => {
    expect(toSlug(null)).toBe('');
    expect(toSlug(undefined)).toBe('');
  });

  it('truncates to the specified maxLength', () => {
    const long = 'a'.repeat(200);
    expect(toSlug(long, { maxLength: 50 })).toHaveLength(50);
  });

  it('preserves numbers in the slug', () => {
    expect(toSlug('Cliente 2026')).toBe('cliente-2026');
  });
});

describe('randomLinkLetters', () => {
  // Fails if a vowel, a «y» or an «l» gets into a new link, or if it gets more or fewer letters.
  it('draws eight consonants', () => {
    const drawn = Array.from({ length: 100 }, () => randomLinkLetters());

    expect(drawn.filter((letters) => !/^[bcdfghjkmnpqrstvwxz]{8}$/.test(letters))).toEqual([]);
  });

  // Fails if the letters are always the same ones.
  it('draws other letters for each link', () => {
    const drawn = Array.from({ length: 100 }, () => randomLinkLetters());

    expect(new Set(drawn).size).toBe(100);
  });
});

describe('toLinkWithLetters', () => {
  // Fails if a new link loses its letters, or starts with a hyphen when there is no name.
  it.each([
    ['a name', 'María López', 'maria-lopez-kdtrmwbz'],
    ['no name at all', '', 'propuesta-kdtrmwbz'],
  ])('writes the link of %s', (_label, name, link) => {
    expect(toLinkWithLetters(name, 'kdtrmwbz', { fallback: 'propuesta' })).toBe(link);
  });

  // Fails if a long name pushes the letters out of the 120 characters of the field, or doubles the hyphen.
  it.each([
    ['inside a word', 'a'.repeat(200), `${'a'.repeat(111)}-kdtrmwbz`],
    ['right after a word', `${'a'.repeat(110)} obra`, `${'a'.repeat(110)}-kdtrmwbz`],
  ])('cuts a long name %s and never the letters', (_label, name, link) => {
    expect(toLinkWithLetters(name, 'kdtrmwbz')).toBe(link);
  });
});
