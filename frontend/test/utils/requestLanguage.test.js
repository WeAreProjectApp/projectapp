/**
 * Tests for pageLanguage: the language that a request asks the API for.
 */
import { pageLanguage } from '../../utils/requestLanguage'

describe('pageLanguage', () => {
  afterEach(() => {
    window.history.pushState({}, '', '/')
  })

  // Fails if a client who reads the portal in one language gets the reasons in the browser's.
  it.each([
    ['/es-co/platform/projects/7/payments', 'es'],
    ['/en-us/platform/login', 'en'],
    ['/en-us', 'en'],
    ['/es-co/proposal/abc?mode=detailed', 'es'],
  ])('takes it from the address %s', (address, language) => {
    window.history.pushState({}, '', address)

    expect(pageLanguage()).toBe(language)
  })

  // Fails if the team reads the reasons in English because its address says en-us.
  it.each(['/panel', '/en-us/panel/clients', '/es-co/panel/proposals/42/edit'])(
    'is always Spanish in the panel: %s',
    (address) => {
      window.history.pushState({}, '', address)

      expect(pageLanguage()).toBe('es')
    },
  )

  // Fails if an address that names no language stops the browser from asking for its own.
  it.each(['/', '/lk/@projectapp', '/en-usual', '/panels'])('is empty for %s', (address) => {
    window.history.pushState({}, '', address)

    expect(pageLanguage()).toBe('')
  })
})
