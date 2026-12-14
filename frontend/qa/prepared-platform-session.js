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

  Object.defineProperty(window, '__projectappQaPreparePlatformSession', {
    value: async (authorization, actor) => {
      try {
        if (!contextAvailable()) return false

        const config = await fetch('/api/auth/config/', {
          ...requestOptions, signal: AbortSignal.timeout(5000),
        })
        if (!config.ok) return false
        const { csrf_token } = await config.json()
        if (!csrf_token || !contextAvailable()) return false

        const result = await fetch('/api/qa-role-session/prepare/', {
          ...requestOptions,
          signal: AbortSignal.timeout(10000),
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf_token },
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
