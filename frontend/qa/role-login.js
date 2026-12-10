import { test as base } from '@playwright/test'
import { openRoleSession } from './role-login-session.js'

export { roleFixture } from './role-login-session.js'

export const test = base.extend({
  roleLogin: async ({ browser }, use, testInfo) => {
    const { trace, screenshot, video } = testInfo.project.use
    if ([trace, screenshot, video].some((setting) => setting && setting !== 'off')) {
      throw new Error('Usa la configuración sin capturas ni trazas de los fixtures de acceso.')
    }
    let active
    try {
      await use(async (options) => {
        const session = await openRoleSession(browser, options)
        await active?.close()
        active = session.context
        if (!session.page) return { fixture: session.fixture }
        return { fixture: session.fixture, page: session.page }
      })
    } finally {
      await active?.close()
    }
  },
})
