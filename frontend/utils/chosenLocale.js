const supportedLocales = ['en-us', 'es-co']

export function readChosenLocale() {
  try {
    const locale = localStorage.getItem('chosen_locale')
    return supportedLocales.includes(locale) ? locale : null
  } catch {
    return null
  }
}

/** Only for a language button: a page that the site opens in some language by itself is not a choice. */
export function saveChosenLocale(locale) {
  if (!supportedLocales.includes(locale)) return

  // Either storage mechanism can be blocked independently.
  try {
    localStorage.setItem('chosen_locale', locale)
  } catch {}
  try {
    document.cookie = `chosen_locale=${locale}; path=/; max-age=31536000; samesite=lax; secure`
  } catch {}
}

export function forgetVisitedLocale() {
  try {
    localStorage.removeItem('preferred_locale')
  } catch {}
  try {
    document.cookie = 'preferred_locale=; path=/; max-age=0'
  } catch {}
}
