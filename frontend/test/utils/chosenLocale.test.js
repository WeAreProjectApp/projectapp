/**
 * @jest-environment-options {"url":"https://example.test/es-co/"}
 */
import { forgetVisitedLocale, readChosenLocale, saveChosenLocale } from '../../utils/chosenLocale'

afterEach(() => {
  jest.restoreAllMocks()
  localStorage.clear()
  document.cookie = 'chosen_locale=; path=/; max-age=0'
  document.cookie = 'preferred_locale=; path=/; max-age=0'
})

it.each(['en-us', 'es-co'])('remembers %s in both stores', (locale) => {
  // Fails if either side loses a supported choice or uses the old key.
  saveChosenLocale(locale)

  expect(localStorage.getItem('chosen_locale')).toBe(locale)
  expect(document.cookie).toBe(`chosen_locale=${locale}`)
  expect(readChosenLocale()).toBe(locale)
})

it('sets a secure site-wide cookie for one year', () => {
  // The cookie getter hides a missing security flag or an incorrect lifetime.
  const write = jest.spyOn(document, 'cookie', 'set')

  saveChosenLocale('es-co')

  expect(write.mock.calls[0][0].toLowerCase().split(/;\s*/)).toEqual(expect.arrayContaining([
    'chosen_locale=es-co', 'path=/', 'max-age=31536000', 'samesite=lax', 'secure',
  ]))
})

it('leaves a valid choice intact when given an unsupported locale', () => {
  // Fails if an invalid value overwrites either copy of the choice.
  saveChosenLocale('en-us')

  saveChosenLocale('fr-fr')

  expect(localStorage.getItem('chosen_locale')).toBe('en-us')
  expect(document.cookie).toBe('chosen_locale=en-us')
})

it('ignores an unsupported value already in storage', () => {
  // Fails if a stale value can select a locale the app cannot load.
  localStorage.setItem('chosen_locale', 'fr-fr')
  expect(readChosenLocale()).toBeNull()

  localStorage.setItem('chosen_locale', 'es-co')
  expect(readChosenLocale()).toBe('es-co')
})

it('tells a choice from a past visit', () => {
  // Fails if the reader falls back to the last page before cleanup runs.
  localStorage.setItem('preferred_locale', 'es-co')
  expect(readChosenLocale()).toBeNull()

  localStorage.setItem('chosen_locale', 'en-us')
  expect(readChosenLocale()).toBe('en-us')
})

it('returns no choice when storage is unreadable', () => {
  // Fails if browser privacy settings prevent language detection.
  // quality: allow-negation-only (without permission to read, no choice is the answer)
  jest.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })

  expect(readChosenLocale()).toBeNull()
})

it('sets the cookie when local storage is full', () => {
  // Fails if the storage error skips the cookie needed for the next visit.
  jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('quota') })

  saveChosenLocale('es-co')

  expect(document.cookie).toBe('chosen_locale=es-co')
})

it('keeps the local choice when cookies are blocked', () => {
  // Fails if a blocked cookie prevents the client from remembering the choice.
  jest.spyOn(document, 'cookie', 'set').mockImplementation(() => { throw new Error('blocked') })

  saveChosenLocale('en-us')

  expect(localStorage.getItem('chosen_locale')).toBe('en-us')
})

it('removes only the last visit', () => {
  // Fails if cleanup loses a newer choice or leaves either old value behind.
  localStorage.setItem('preferred_locale', 'es-co')
  document.cookie = 'preferred_locale=es-co; path=/'
  saveChosenLocale('en-us')

  forgetVisitedLocale()

  expect(localStorage.getItem('preferred_locale')).toBeNull()
  expect(localStorage.getItem('chosen_locale')).toBe('en-us')
  expect(document.cookie).toBe('chosen_locale=en-us')
})

it('expires the old cookie when local storage is blocked', () => {
  // Fails if a blocked removal prevents the independent cookie cleanup.
  document.cookie = 'preferred_locale=es-co; path=/'
  jest.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => { throw new Error('blocked') })

  forgetVisitedLocale()

  expect(document.cookie).toBe('')
})

it('cleans local storage when cookies are blocked', () => {
  // Fails if a cookie error interrupts startup, or if the cleanup takes the choice with it.
  localStorage.setItem('preferred_locale', 'es-co')
  localStorage.setItem('chosen_locale', 'en-us')
  jest.spyOn(document, 'cookie', 'set').mockImplementation(() => { throw new Error('blocked') })

  forgetVisitedLocale()

  expect(localStorage.getItem('preferred_locale')).toBeNull()
  expect(localStorage.getItem('chosen_locale')).toBe('en-us')
})
