import { usePlatformFeaturesStore } from '~/stores/platform-features'

import { usePlatformAuthStore } from '~/stores/platform-auth'

const SECOND_TRY_AFTER_MS = 1000

export default defineNuxtRouteMiddleware(async (to) => {
  // Strip optional i18n locale prefix (e.g. /en-us, /es-co) for path matching
  const rawPath = to.path.replace(/^\/[a-z]{2}(-[a-z]{2})?(?=\/)/, '')

  if (!rawPath.startsWith('/platform')) return

  // Extract locale prefix from the current path for redirects
  const localeMatch = to.path.match(/^\/([a-z]{2}(-[a-z]{2})?)(?=\/)/)
  const prefix = localeMatch ? `/${localeMatch[1]}` : ''
  const lp = (path) => `${prefix}${path}`

  const authStore = usePlatformAuthStore()
  authStore.hydrate()
  const landing = async () => {
    if (!authStore.isClient) return '/platform/dashboard'
    const features = usePlatformFeaturesStore()
    if (!await features.refresh()) return '/platform/projects'
    return features.enabled('platform.documents') ? '/platform/documents' : '/platform/projects'
  }

  const isLoginPage = rawPath === '/platform/login'
  const isVerifyPage = rawPath === '/platform/verify'
  const isCompleteProfilePage = rawPath === '/platform/complete-profile'
  const isPasswordResetPage =
    rawPath === '/platform/forgot-password'
    || rawPath === '/platform/verify-code'
    || rawPath === '/platform/reset-password'
  const redirectTarget = lp(`/platform/login?redirect=${encodeURIComponent(to.fullPath)}`)

  // The platform layout draws the rest of the pages, and says it when the access could not be checked. These are on their own.
  const layoutCanTell = !(isLoginPage || isVerifyPage || isPasswordResetPage || isCompleteProfilePage)

  if (authStore.accessToken && !authStore.hasValidatedSession) {
    const unanswered = ({ success, sessionEnded }) => !success && !sessionEnded
    let answer = await authStore.fetchMe()
    if (layoutCanTell && unanswered(answer)) {
      // A server that is restarting, or that asks to slow down, usually answers the second time. A refusal never waits.
      await new Promise((resolve) => { setTimeout(resolve, SECOND_TRY_AFTER_MS) })
      answer = await authStore.fetchMe()
      // Not checked is not ended, and it is not allowed either: nothing is decided with the profile that the browser keeps.
      if (unanswered(answer)) return
    }
    if (answer.sessionEnded) {
      authStore.logout()
      if (!isLoginPage && !isVerifyPage && !isPasswordResetPage) {
        return navigateTo(redirectTarget)
      }
    }
  }

  // Password-recovery pages are public (no auth check, no redirect to login).
  if (isPasswordResetPage) {
    return
  }

  if (isLoginPage) {
    if (authStore.isAuthenticated && authStore.isOnboarded) {
      if (authStore.needsProfileCompletion) {
        return navigateTo(lp('/platform/complete-profile'))
      }
      return navigateTo(lp(await landing()))
    }

    if (authStore.hasVerificationToken && !authStore.isOnboarded) {
      return navigateTo(lp('/platform/verify'))
    }

    return
  }

  if (isVerifyPage) {
    if (authStore.isAuthenticated && authStore.isOnboarded) {
      if (authStore.needsProfileCompletion) {
        return navigateTo(lp('/platform/complete-profile'))
      }
      return navigateTo(lp(await landing()))
    }

    if (!authStore.hasVerificationToken && !authStore.isAuthenticated) {
      return navigateTo(lp('/platform/login'))
    }

    return
  }

  if (!authStore.accessToken) {
    return navigateTo(redirectTarget)
  }

  if (!authStore.isOnboarded) {
    return navigateTo(lp('/platform/verify'))
  }

  if (isCompleteProfilePage) {
    if (authStore.profileCompleted) {
      return navigateTo(lp('/platform/dashboard'))
    }
    return
  }

  if (authStore.needsProfileCompletion) {
    return navigateTo(lp('/platform/complete-profile'))
  }

  if (authStore.isClient && rawPath !== '/platform/unavailable') {
    const features = usePlatformFeaturesStore()
    // Only an answer takes the person out of the address. Without one, the layout says that it could not be checked.
    const answered = await features.refresh()
    if (answered && !features.routeAllowed(rawPath)) return navigateTo(lp('/platform/unavailable'))
  }

  if (to.meta.platformRole === 'admin' && authStore.role !== 'admin') {
    return navigateTo(lp('/platform/dashboard'))
  }

  if (to.meta.platformRole === 'client' && authStore.role !== 'client') {
    return navigateTo(lp('/platform/dashboard'))
  }
})
