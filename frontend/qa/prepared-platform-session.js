import { readPlatformSession } from '~/composables/usePlatformApi'
import { usePlatformAuthStore } from '~/stores/platform-auth'

const loginRoute = /^\/(?:es-co|en-us)\/platform\/login\/?$/
const requestOptions = { credentials: 'same-origin', redirect: 'error', cache: 'no-store' }

function contextAvailable() {
  const stored = readPlatformSession()
  return loginRoute.test(location.pathname)
    && window.opener?.location.origin === location.origin
    && window.opener.location.pathname.replace(/\/$/, '') === '/__qa/admission'
    && !stored.accessToken && !stored.refreshToken && !stored.verificationToken
}

export function installPreparedPlatformSession(nuxtApp) {
  if (!loginRoute.test(location.pathname)) return

  // Wait for the ordinary login page's configuration and its matching CSRF cookie.
  const platformConfig = new Promise((resolve) => {
    nuxtApp.vueApp.provide('projectappQaPlatformAccessConfig', resolve)
  })

  Object.defineProperty(window, '__projectappQaPreparePlatformSession', {
    value: async (authorization, actor) => {
      try {
        if (!contextAvailable()) return false

        let timer
        const csrfToken = await Promise.race([
          platformConfig,
          new Promise((resolve) => { timer = setTimeout(resolve, 15000, null) }),
        ]).finally(() => clearTimeout(timer))
        if (!csrfToken || !contextAvailable()) return false

        const result = await fetch('/api/qa-role-session/prepare/', {
          ...requestOptions,
          signal: AbortSignal.timeout(10000),
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
          body: JSON.stringify(authorization),
        })
        if (!result.ok) return false
        const { tokens, user, requires_verification } = await result.json()
        if (
          !contextAvailable() || requires_verification !== false
          || !tokens?.access || !tokens?.refresh || user?.user_id !== actor.id || user.role !== actor.role
        ) return false

        usePlatformAuthStore(nuxtApp.$pinia).applyAuthenticatedSession(tokens, user)
        return true
      } catch {
        return false
      }
    },
  })
}
