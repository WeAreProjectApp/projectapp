const mockFeatures = { refresh: jest.fn(), routeAllowed: jest.fn(), enabled: () => true }
jest.mock('~/stores/platform-features', () => ({ usePlatformFeaturesStore: () => mockFeatures }))
/**
 * Tests for the platform-auth route middleware — role-aware landing, and what it does when the server does not answer.
 *
 * The changeset routes authenticated clients to the document portal
 * (/platform/documents) from the login and verify pages, while admins keep
 * landing on the dashboard. Nuxt auto-imports (defineNuxtRouteMiddleware,
 * navigateTo) are stubbed as globals, mirroring the composable tests.
 */
global.defineNuxtRouteMiddleware = (fn) => fn
global.navigateTo = jest.fn((path) => path)

const mockAuth = {
  hydrate: jest.fn(),
  fetchMe: jest.fn(),
  logout: jest.fn(),
  accessToken: 'tok',
  hasValidatedSession: true,
  isAuthenticated: true,
  isOnboarded: true,
  needsProfileCompletion: false,
  profileCompleted: true,
  hasVerificationToken: false,
  role: 'client',
  isClient: true,
}
jest.mock('~/stores/platform-auth', () => ({
  usePlatformAuthStore: () => mockAuth,
}))

const middleware = require('../../middleware/platform-auth').default

beforeEach(() => {
  mockFeatures.refresh.mockResolvedValue(true)
  mockFeatures.routeAllowed.mockReturnValue(true)
})

describe('platform-auth middleware — role-aware landing', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    Object.assign(mockAuth, {
      hasValidatedSession: true,
      isAuthenticated: true,
      isOnboarded: true,
      needsProfileCompletion: false,
      isClient: true,
      role: 'client',
    })
  })

  it('sends an authenticated client from the login page to the documents portal', async () => {
    mockAuth.isClient = true
    await middleware({ path: '/platform/login', fullPath: '/platform/login' })
    expect(global.navigateTo).toHaveBeenCalledWith('/platform/documents')
  })

  it('sends an authenticated admin from the login page to the dashboard', async () => {
    mockAuth.isClient = false
    mockAuth.role = 'admin'
    await middleware({ path: '/platform/login', fullPath: '/platform/login' })
    expect(global.navigateTo).toHaveBeenCalledWith('/platform/dashboard')
  })

  it('sends a verified client to the documents portal preserving the locale prefix', async () => {
    mockAuth.isClient = true
    await middleware({ path: '/es-co/platform/verify', fullPath: '/es-co/platform/verify' })
    expect(global.navigateTo).toHaveBeenCalledWith('/es-co/platform/documents')
  })
})

describe('platform-auth middleware — a session that still has to be checked', () => {
  const documents = { path: '/platform/documents', fullPath: '/platform/documents?from=email', meta: { platformRole: 'client' } }
  const noAnswer = { success: false, sessionEnded: false }

  beforeEach(() => {
    jest.useFakeTimers()
    jest.clearAllMocks()
    mockAuth.fetchMe.mockReset()
    Object.assign(mockAuth, {
      hasValidatedSession: false,
      isAuthenticated: true,
      isOnboarded: true,
      needsProfileCompletion: false,
      isClient: true,
      role: 'client',
    })
  })

  afterEach(() => {
    jest.useRealTimers()
  })

  it('asks again one second later when the server does not answer', async () => {
    // Fails if one missed answer, as in a restart, is enough to stop at the notice.
    mockAuth.fetchMe.mockResolvedValueOnce(noAnswer).mockResolvedValueOnce({ success: true })

    const visit = middleware(documents)
    await jest.advanceTimersByTimeAsync(999)
    expect(mockAuth.fetchMe).toHaveBeenCalledTimes(1)
    await jest.advanceTimersByTimeAsync(1)

    expect(await visit).toBe(undefined)
    expect(mockAuth.fetchMe).toHaveBeenCalledTimes(2)
    expect(mockFeatures.refresh).toHaveBeenCalledTimes(1)
  })

  it('stays in the address and decides nothing when the server does not answer twice', async () => {
    // Fails if the person loses the address, or if the profile that the browser keeps decides where to go.
    Object.assign(mockAuth, { isOnboarded: false, needsProfileCompletion: true, role: 'admin' })
    mockAuth.fetchMe.mockResolvedValue(noAnswer)

    const visit = middleware(documents)
    await jest.advanceTimersByTimeAsync(1000)

    expect(await visit).toBe(undefined)
    expect(global.navigateTo).not.toHaveBeenCalled()
    expect(mockAuth.logout).not.toHaveBeenCalled()
    expect(mockFeatures.refresh).not.toHaveBeenCalled()
  })

  it('goes to the login page at once, with the way back, when the server ends the session', async () => {
    // The clock does not move: a refusal that waited would leave this test without an answer.
    mockAuth.fetchMe.mockResolvedValueOnce({ success: false, sessionEnded: true })

    await middleware(documents)

    expect(mockAuth.fetchMe).toHaveBeenCalledTimes(1)
    expect(mockAuth.logout).toHaveBeenCalledTimes(1)
    expect(global.navigateTo).toHaveBeenCalledWith('/platform/login?redirect=%2Fplatform%2Fdocuments%3Ffrom%3Demail')
  })

  it('goes to the login page when the second answer ends the session', async () => {
    mockAuth.fetchMe.mockResolvedValueOnce(noAnswer).mockResolvedValueOnce({ success: false, sessionEnded: true })

    const visit = middleware(documents)
    await jest.advanceTimersByTimeAsync(1000)
    await visit

    expect(mockAuth.logout).toHaveBeenCalledTimes(1)
    expect(global.navigateTo).toHaveBeenCalledWith('/platform/login?redirect=%2Fplatform%2Fdocuments%3Ffrom%3Demail')
  })

  it.each([
    ['login', '/platform/documents'],
    ['verify', '/platform/documents'],
    ['complete-profile', '/platform/dashboard'],
  ])('goes on from %s with the saved profile, because that page cannot show the notice', async (page, destination) => {
    // The clock does not move here either: these pages do not wait for a second answer.
    mockAuth.fetchMe.mockResolvedValueOnce(noAnswer)

    await middleware({ path: `/platform/${page}`, fullPath: `/platform/${page}`, meta: {} })

    expect(global.navigateTo).toHaveBeenCalledWith(destination)
  })
})

describe('platform-auth middleware — a page that depends on what is available', () => {
  const documents = { path: '/en-us/platform/documents', fullPath: '/en-us/platform/documents', meta: {} }

  beforeEach(() => {
    jest.clearAllMocks()
    Object.assign(mockAuth, { hasValidatedSession: true, isAuthenticated: true, isOnboarded: true, needsProfileCompletion: false, isClient: true, role: 'client' })
    mockFeatures.routeAllowed.mockReturnValue(false)
  })

  it('leaves the address only when the server says that it is not available', async () => {
    await middleware(documents)

    expect(mockFeatures.routeAllowed).toHaveBeenCalledWith('/platform/documents')
    expect(global.navigateTo).toHaveBeenCalledWith('/en-us/platform/unavailable')
  })

  it('stays in the address when the server does not say', async () => {
    // Fails if a missed answer takes the client to «not available», where the requested address is lost.
    mockFeatures.refresh.mockResolvedValue(false)

    expect(await middleware(documents)).toBe(undefined)
    expect(global.navigateTo).not.toHaveBeenCalled()
  })

  it('still sends the client out of a page of the team when the server does not say what is available', async () => {
    mockFeatures.refresh.mockResolvedValue(false)

    await middleware({ path: '/platform/clients', fullPath: '/platform/clients', meta: { platformRole: 'admin' } })

    expect(global.navigateTo).toHaveBeenCalledWith('/platform/dashboard')
  })
})
