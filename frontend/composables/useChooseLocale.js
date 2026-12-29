import { saveChosenLocale } from '~/utils/chosenLocale'

export function useChooseLocale() {
  const switchLocalePath = useSwitchLocalePath()

  return (locale) => {
    const path = switchLocalePath(locale)
    if (!path) return

    saveChosenLocale(locale)
    return navigateTo(path)
  }
}
