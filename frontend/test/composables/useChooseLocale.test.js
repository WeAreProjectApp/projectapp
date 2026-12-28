/**
 * @jest-environment-options {"url":"https://example.test/"}
 */
import { useChooseLocale } from '../../composables/useChooseLocale'

afterEach(() => {
  delete global.useSwitchLocalePath
  delete global.navigateTo
  localStorage.clear()
  document.cookie = 'chosen_locale=; path=/; max-age=0'
})

it('saves the choice before navigation starts', () => {
  // Fails if navigation can unload the page before either write.
  global.useSwitchLocalePath = () => (locale) => `/${locale}/about-us`
  global.navigateTo = jest.fn(() => ({
    stored: localStorage.getItem('chosen_locale'),
    cookie: document.cookie,
  }))
  const chooseLocale = useChooseLocale()

  chooseLocale('es-co')

  expect(global.navigateTo).toHaveBeenCalledWith('/es-co/about-us')
  expect(global.navigateTo).toHaveReturnedWith({ stored: 'es-co', cookie: 'chosen_locale=es-co' })
})

it('ignores a choice without a destination', () => {
  // Fails if a missing translation still changes the next visit.
  global.useSwitchLocalePath = () => () => ''
  global.navigateTo = jest.fn()
  const chooseLocale = useChooseLocale()

  chooseLocale('en-us')

  expect(global.navigateTo).not.toHaveBeenCalled()
  expect(localStorage.getItem('chosen_locale')).toBeNull()
  expect(document.cookie).toBe('')
})
