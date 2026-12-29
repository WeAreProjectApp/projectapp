/**
 * @jest-environment-options {"url":"https://example.test/es-co/"}
 */
afterEach(() => {
  delete global.defineNuxtPlugin
  localStorage.clear()
  document.cookie = 'preferred_locale=; path=/; max-age=0'
  document.cookie = 'chosen_locale=; path=/; max-age=0'
})

it('discards the last visit at startup without creating a choice', () => {
  // Fails if the plugin leaves a visit behind or promotes it to a choice.
  global.defineNuxtPlugin = (setup) => setup
  localStorage.setItem('preferred_locale', 'en-us')
  document.cookie = 'preferred_locale=en-us; path=/'

  require('../../plugins/forget-visited-locale.client').default()

  expect(localStorage.getItem('preferred_locale')).toBeNull()
  expect(localStorage.getItem('chosen_locale')).toBeNull()
  expect(document.cookie).toBe('')
})
