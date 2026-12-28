import { forgetVisitedLocale } from '~/utils/chosenLocale'

// Older versions saved every visit as a preference. Remove this plugin
// after December 2027, when the last of those cookies has expired.
export default defineNuxtPlugin(() => {
  forgetVisitedLocale()
})
