import { setActivePinia, createPinia } from 'pinia'
import { usePlatformAuthStore } from '../../stores/platform-auth'

jest.mock('../../composables/usePlatformApi', () => {
  const mockPost = jest.fn()
  const mockGet = jest.fn()
  const mockPatch = jest.fn()
  const mockRequest = jest.fn()
  const mockRefresh = jest.fn()
  return {
    usePlatformApi: () => ({
      post: mockPost,
      get: mockGet,
      patch: mockPatch,
      request: mockRequest,
      refreshPlatformAccessToken: mockRefresh,
    }),
    readPlatformSession: jest.fn(() => ({
      accessToken: '',
      refreshToken: '',
      user: null,
      verificationToken: '',
      pendingEmail: '',
    })),
    writePlatformSession: jest.fn(),
    clearPlatformSession: jest.fn(),
    __mockPost: mockPost,
    __mockGet: mockGet,
    __mockPatch: mockPatch,
    __mockRequest: mockRequest,
    __mockRefresh: mockRefresh,
  }
})

const {
  readPlatformSession,
  writePlatformSession: _writePlatformSession,
  clearPlatformSession,
  __mockPost: mockPost,
  __mockGet: mockGet,
  __mockPatch: mockPatch,
  __mockRequest: mockRequest,
  __mockRefresh: mockRefresh,
} = require('../../composables/usePlatformApi')

describe('usePlatformAuthStore', () => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = usePlatformAuthStore()
    jest.clearAllMocks()
  })

  describe('initial state', () => {
    it('starts unauthenticated with empty tokens', () => {
      expect(store.isAuthenticated).toBe(false)
      expect(store.accessToken).toBe('')
      expect(store.refreshToken).toBe('')
      expect(store.user).toBeNull()
      expect(store.role).toBe('')
    })

    it('starts with loading flags as false', () => {
      expect(store.isLoading).toBe(false)
      expect(store.isVerifying).toBe(false)
    })
  })

  describe('getters', () => {
    it('isAdmin returns true when role is admin', () => {
      store.role = 'admin'

      expect(store.isAdmin).toBe(true)
      expect(store.isClient).toBe(false)
    })

    it('isClient returns true when role is client', () => {
      store.role = 'client'

      expect(store.isClient).toBe(true)
      expect(store.isAdmin).toBe(false)
    })

    it('displayName returns user full name', () => {
      store.user = { first_name: 'Juan', last_name: 'Pérez', email: 'j@t.com' }

      expect(store.displayName).toBe('Juan Pérez')
    })

    it('displayName falls back to email when no name', () => {
      store.user = { first_name: '', last_name: '', email: 'j@t.com' }

      expect(store.displayName).toBe('j@t.com')
    })

    it('displayName returns ProjectApp when no user', () => {
      store.user = null

      expect(store.displayName).toBe('ProjectApp')
    })

    it('userInitials returns first letters of name', () => {
      store.user = { first_name: 'Juan', last_name: 'Pérez', email: 'j@t.com' }

      expect(store.userInitials).toBe('JP')
    })

    it('userInitials returns PA when no user', () => {
      store.user = null

      expect(store.userInitials).toBe('PA')
    })

    it('hasVerificationToken returns true when token exists', () => {
      store.verificationToken = 'some-token'

      expect(store.hasVerificationToken).toBe(true)
    })

    it('needsProfileCompletion returns true when onboarded but not completed', () => {
      store.isOnboarded = true
      store.profileCompleted = false

      expect(store.needsProfileCompletion).toBe(true)
    })

    it('needsProfileCompletion returns false when profile is completed', () => {
      store.isOnboarded = true
      store.profileCompleted = true

      expect(store.needsProfileCompletion).toBe(false)
    })
  })

  describe('getters edge cases', () => {
    it('displayName returns ProjectApp when user has no name and no email', () => {
      store.user = { first_name: '', last_name: '', email: '' }

      expect(store.displayName).toBe('ProjectApp')
    })

    it('userInitials returns single letter when user has only email', () => {
      store.user = { first_name: '', last_name: '', email: 'admin@test.com' }

      expect(store.userInitials).toBe('A')
    })

    it('userInitials returns PA when user has no name and no email', () => {
      store.user = { first_name: '', last_name: '', email: '' }

      expect(store.userInitials).toBe('P')
    })

    it('needsProfileCompletion returns false when not onboarded', () => {
      store.isOnboarded = false
      store.profileCompleted = false

      expect(store.needsProfileCompletion).toBe(false)
    })
  })

  describe('hydrate edge cases', () => {
    it('sets role to empty string when session user has no role field', () => {
      readPlatformSession.mockReturnValueOnce({
        accessToken: 'tok',
        refreshToken: 'ref',
        user: { is_onboarded: true, profile_completed: false },
        verificationToken: '',
        pendingEmail: '',
      })

      store.hydrate()

      expect(store.role).toBe('')
    })
  })

  describe('login', () => {
    it('returns error when email or password is empty', async () => {
      const result = await store.login({ email: '', password: '' })

      expect(result.success).toBe(false)
      expect(store.error).toBeTruthy()
      expect(mockPost).not.toHaveBeenCalled()
    })

    it('sets authenticated session on successful login without verification', async () => {
      mockPost.mockResolvedValueOnce({
        data: {
          requires_verification: false,
          tokens: { access: 'acc', refresh: 'ref' },
          user: { role: 'admin', is_onboarded: true, profile_completed: true },
        },
      })

      const result = await store.login({ email: 'a@b.com', password: 'pass' })

      expect(result.success).toBe(true)
      expect(result.requiresVerification).toBe(false)
      expect(store.isAuthenticated).toBe(true)
      expect(store.accessToken).toBe('acc')
      expect(store.role).toBe('admin')
    })

    it('sets verification state when verification is required', async () => {
      mockPost.mockResolvedValueOnce({
        data: {
          requires_verification: true,
          verification_token: 'v-token',
          email: 'c@d.com',
        },
      })

      const result = await store.login({ email: 'c@d.com', password: 'temp' })

      expect(result.success).toBe(true)
      expect(result.requiresVerification).toBe(true)
      expect(store.verificationToken).toBe('v-token')
      expect(store.isAuthenticated).toBe(false)
    })

    it('sets error on API failure', async () => {
      mockPost.mockRejectedValueOnce({
        response: { data: { detail: 'Credenciales incorrectas.' } },
      })

      const result = await store.login({ email: 'a@b.com', password: 'wrong' })

      expect(result.success).toBe(false)
      expect(store.error).toBe('Credenciales incorrectas.')
    })

    it('attaches recaptcha_token to body when provided', async () => {
      mockPost.mockResolvedValueOnce({
        data: { requires_verification: false, tokens: { access: 'a', refresh: 'r' }, user: {} },
      })

      await store.login({ email: 'a@b.com', password: 'p', recaptcha_token: 'cap-token' })

      expect(mockPost).toHaveBeenCalledWith(
        'login/',
        expect.objectContaining({ recaptcha_token: 'cap-token' }),
        expect.any(Object),
      )
    })

    it('uses fallback message when detail is absent in error', async () => {
      mockPost.mockRejectedValueOnce(new Error('network'))

      const result = await store.login({ email: 'a@b.com', password: 'pass' })

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos iniciar sesión en este momento.')
    })

    it('resets isLoading after completion', async () => {
      mockPost.mockResolvedValueOnce({
        data: { requires_verification: false, tokens: { access: 'a', refresh: 'r' }, user: {} },
      })

      await store.login({ email: 'a@b.com', password: 'p' })

      expect(store.isLoading).toBe(false)
    })

    it('sends recaptcha_token in body when provided', async () => {
      mockPost.mockResolvedValueOnce({
        data: { requires_verification: false, tokens: { access: 'a', refresh: 'r' }, user: {} },
      })

      await store.login({ email: 'a@b.com', password: 'p', recaptcha_token: 'rc-123' })

      expect(mockPost).toHaveBeenCalledWith(
        'login/',
        expect.objectContaining({ recaptcha_token: 'rc-123' }),
        expect.any(Object),
      )
    })

    it('omits recaptcha_token from body when absent', async () => {
      mockPost.mockResolvedValueOnce({
        data: { requires_verification: false, tokens: { access: 'a', refresh: 'r' }, user: {} },
      })

      await store.login({ email: 'a@b.com', password: 'p' })

      const body = mockPost.mock.calls[0][1]
      expect(body).not.toHaveProperty('recaptcha_token')
    })

    it('uses fallback message when login error has no detail', async () => {
      mockPost.mockRejectedValueOnce({})

      const result = await store.login({ email: 'a@b.com', password: 'p' })

      expect(result.message).toBe('No pudimos iniciar sesión en este momento.')
    })
  })

  describe('verify', () => {
    beforeEach(() => {
      store.verificationToken = 'v-token'
    })

    it('returns error when no verification token', async () => {
      store.verificationToken = ''

      const result = await store.verify({ code: '123456', newPassword: 'Pass1234' })

      expect(result.success).toBe(false)
      expect(mockPost).not.toHaveBeenCalled()
    })

    it('returns error for invalid code format', async () => {
      const result = await store.verify({ code: '123', newPassword: 'Pass1234' })

      expect(result.success).toBe(false)
      expect(store.error).toContain('6 dígitos')
    })

    it('returns error for short password', async () => {
      const result = await store.verify({ code: '123456', newPassword: 'short' })

      expect(result.success).toBe(false)
      expect(store.error).toContain('8 caracteres')
    })

    it('sets authenticated session on successful verification', async () => {
      mockPost.mockResolvedValueOnce({
        data: {
          tokens: { access: 'new-acc', refresh: 'new-ref' },
          user: { role: 'client', is_onboarded: true, profile_completed: false },
        },
      })

      const result = await store.verify({ code: '123456', newPassword: 'NewPass1!' })

      expect(result.success).toBe(true)
      expect(store.isAuthenticated).toBe(true)
      expect(store.accessToken).toBe('new-acc')
    })

    it('uses fallback message when detail is absent in error', async () => {
      mockPost.mockRejectedValueOnce(new Error('network'))

      const result = await store.verify({ code: '123456', newPassword: 'NewPass1!' })

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos completar la verificación.')
    })

    it('treats missing code as empty string', async () => {
      const result = await store.verify({ newPassword: 'Pass1234' })

      expect(result.success).toBe(false)
      expect(store.error).toContain('6 dígitos')
    })

    it('treats missing newPassword as empty string', async () => {
      const result = await store.verify({ code: '123456' })

      expect(result.success).toBe(false)
      expect(store.error).toContain('8 caracteres')
    })

    it('sets error on verification failure', async () => {
      mockPost.mockRejectedValueOnce({
        response: { data: { detail: 'Código incorrecto.' } },
      })

      const result = await store.verify({ code: '999999', newPassword: 'Pass1234' })

      expect(result.success).toBe(false)
      expect(store.error).toBe('Código incorrecto.')
    })

    it('uses fallback message when verify error has no detail', async () => {
      mockPost.mockRejectedValueOnce({})

      const result = await store.verify({ code: '123456', newPassword: 'Pass1234' })

      expect(result.message).toBe('No pudimos completar la verificación.')
    })

    it('rejects empty code string', async () => {
      const result = await store.verify({ code: '', newPassword: 'Pass1234' })

      expect(result.success).toBe(false)
      expect(store.error).toContain('6 dígitos')
    })

    it('rejects code with non-digit characters', async () => {
      const result = await store.verify({ code: 'abc123', newPassword: 'Pass1234' })

      expect(result.success).toBe(false)
      expect(store.error).toContain('6 dígitos')
    })
  })

  describe('resendCode', () => {
    it('returns error when no verification token', async () => {
      store.verificationToken = ''

      const result = await store.resendCode()

      expect(result.success).toBe(false)
    })

    it('sends resend request on success', async () => {
      store.verificationToken = 'v-token'
      mockPost.mockResolvedValueOnce({
        data: { detail: 'Código reenviado.' },
      })

      const result = await store.resendCode()

      expect(result.success).toBe(true)
      expect(mockPost).toHaveBeenCalledWith(
        'resend-code/',
        {},
        expect.objectContaining({ token: 'v-token' }),
      )
    })

    it('uses fallback message when response has no detail', async () => {
      store.verificationToken = 'v-token'
      mockPost.mockResolvedValueOnce({ data: {} })

      const result = await store.resendCode()

      expect(result.success).toBe(true)
      expect(result.message).toBe('Código reenviado.')
    })

    it('sets error on API failure', async () => {
      store.verificationToken = 'v-token'
      mockPost.mockRejectedValueOnce({
        response: { data: { detail: 'Código expirado.' } },
      })

      const result = await store.resendCode()

      expect(result.success).toBe(false)
      expect(store.error).toBe('Código expirado.')
      expect(store.isVerifying).toBe(false)
    })

    it('uses fallback message when no detail in error', async () => {
      store.verificationToken = 'v-token'
      mockPost.mockRejectedValueOnce({
        response: { data: {} },
      })

      const result = await store.resendCode()

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos reenviar el código.')
    })
  })

  describe('fetchMe', () => {
    it('returns error when no access token', async () => {
      store.accessToken = ''

      const result = await store.fetchMe()

      expect(result.success).toBe(false)
    })

    it('populates user data on success', async () => {
      store.accessToken = 'tok'
      mockGet.mockResolvedValueOnce({
        data: { role: 'client', is_onboarded: true, profile_completed: true, email: 'c@d.com' },
      })

      const result = await store.fetchMe()

      expect(result.success).toBe(true)
      expect(store.role).toBe('client')
      expect(store.isOnboarded).toBe(true)
      expect(store.profileCompleted).toBe(true)
      expect(store.hasValidatedSession).toBe(true)
    })

    it('sets role to empty string when role absent from response', async () => {
      store.accessToken = 'tok'
      mockGet.mockResolvedValueOnce({
        data: { is_onboarded: true, profile_completed: true, email: 'c@d.com' },
      })

      const result = await store.fetchMe()

      expect(result.success).toBe(true)
      expect(store.role).toBe('')
    })

    it('uses fallback message when detail is absent', async () => {
      store.accessToken = 'tok'
      mockGet.mockRejectedValueOnce(new Error('network'))

      const result = await store.fetchMe()

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos cargar tu perfil.')
    })

    it.each([401, 403])('ends the session when the server answers %i', async (status) => {
      Object.assign(store, { accessToken: 'tok', isAuthenticated: true, user: { role: 'client' } })
      mockGet.mockRejectedValueOnce({
        response: { status, data: { detail: 'Token inválido.' } },
      })

      const result = await store.fetchMe()

      expect(result).toEqual({ success: false, message: 'Token inválido.', sessionEnded: true })
      expect(store.isAuthenticated).toBe(false)
      expect(store.accessToken).toBe('')
    })

    it.each([
      ['a dropped connection', new Error('network')],
      ['a server that is restarting', { response: { status: 502, data: null } }],
      ['too many requests', { response: { status: 429, data: {} } }],
    ])('keeps the session after %s', async (_case, failure) => {
      // Bug caught: a client who opens the portal during a deploy has to log in again.
      const user = { role: 'client', email: 'c@d.com' }
      Object.assign(store, { accessToken: 'tok', isAuthenticated: true, user })
      mockGet.mockRejectedValueOnce(failure)

      const result = await store.fetchMe()

      expect(result).toEqual({ success: false, message: 'No pudimos cargar tu perfil.', sessionEnded: false })
      expect(store.accessToken).toBe('tok')
      expect(store.isAuthenticated).toBe(true)
      expect(store.user).toEqual(user)
      expect(store.hasValidatedSession).toBe(false)
    })

    it('ends a session with no saved profile to go on with', async () => {
      // Bug caught: an impersonation whose profile never loaded stays open, with no role.
      Object.assign(store, { accessToken: 'tok', isAuthenticated: true, user: null })
      mockGet.mockRejectedValueOnce(new Error('network'))

      const result = await store.fetchMe()

      expect(result.sessionEnded).toBe(true)
      expect(store.accessToken).toBe('')
    })
  })

  describe('updateProfile', () => {
    it('updates user data on success', async () => {
      mockPatch.mockResolvedValueOnce({
        data: { role: 'client', is_onboarded: true, profile_completed: true, first_name: 'Updated' },
      })

      const result = await store.updateProfile({ first_name: 'Updated' })

      expect(result.success).toBe(true)
      expect(store.user.first_name).toBe('Updated')
    })

    it('keeps existing role when response has empty role', async () => {
      store.role = 'admin'
      mockPatch.mockResolvedValueOnce({
        data: { role: '', is_onboarded: true, profile_completed: true },
      })

      await store.updateProfile({ first_name: 'X' })

      expect(store.role).toBe('admin')
    })

    it('sets error on failure', async () => {
      mockPatch.mockRejectedValueOnce({
        response: { data: { detail: 'Error al actualizar.' } },
      })

      const result = await store.updateProfile({ first_name: 'X' })

      expect(result.success).toBe(false)
      expect(store.error).toBe('Error al actualizar.')
    })

    it('uses fallback message when detail is absent', async () => {
      mockPatch.mockRejectedValueOnce(new Error('network'))

      const result = await store.updateProfile({ first_name: 'X' })

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos actualizar tu perfil.')
    })

    it('errors is undefined when error has no response', async () => {
      mockPatch.mockRejectedValueOnce(new Error('network'))

      const result = await store.updateProfile({})

      expect(result.errors).toBeUndefined()
    })
  })

  describe('uploadAvatar', () => {
    it('updates user on success', async () => {
      mockRequest.mockResolvedValueOnce({
        data: { email: 'a@b.com', avatar: '/media/x.png' },
      })

      const result = await store.uploadAvatar(new File(['x'], 'x.png'))

      expect(result.success).toBe(true)
      expect(store.user.avatar).toBe('/media/x.png')
    })

    it('uses fallback message when detail is absent', async () => {
      mockRequest.mockRejectedValueOnce(new Error('network'))

      const result = await store.uploadAvatar(new File(['x'], 'x.png'))

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos actualizar tu avatar.')
    })

    it('uses error detail from response when present', async () => {
      mockRequest.mockRejectedValueOnce({
        response: { data: { detail: 'Archivo muy grande.' } },
      })

      const result = await store.uploadAvatar(new File(['x'], 'x.png'))

      expect(result.success).toBe(false)
      expect(store.error).toBe('Archivo muy grande.')
    })
  })

  describe('completeProfile', () => {
    it('updates profile data on success', async () => {
      mockRequest.mockResolvedValueOnce({
        data: { role: 'client', is_onboarded: true, profile_completed: true },
      })

      const result = await store.completeProfile(new FormData())

      expect(result.success).toBe(true)
      expect(store.profileCompleted).toBe(true)
    })

    it('sets error on failure', async () => {
      mockRequest.mockRejectedValueOnce({
        response: { data: { detail: 'Error al completar perfil.' } },
      })

      const result = await store.completeProfile(new FormData())

      expect(result.success).toBe(false)
      expect(store.error).toBe('Error al completar perfil.')
      expect(store.isLoading).toBe(false)
    })

    it('uses fallback message when no detail in error response', async () => {
      mockRequest.mockRejectedValueOnce({
        response: { data: {} },
      })

      const result = await store.completeProfile(new FormData())

      expect(result.success).toBe(false)
      expect(store.error).toBe('No pudimos completar tu perfil.')
    })

    it('keeps existing role when response has empty role', async () => {
      store.role = 'client'
      mockRequest.mockResolvedValueOnce({
        data: { role: '', is_onboarded: true, profile_completed: true },
      })

      await store.completeProfile(new FormData())

      expect(store.role).toBe('client')
    })

    it('errors is undefined when error has no response', async () => {
      mockRequest.mockRejectedValueOnce(new Error('network'))

      const result = await store.completeProfile(new FormData())

      expect(result.errors).toBeUndefined()
    })
  })

  describe('applyVerificationState', () => {
    it('pendingEmail defaults to empty string when not provided', () => {
      store.applyVerificationState('v-token')

      expect(store.pendingEmail).toBe('')
      expect(store.verificationToken).toBe('v-token')
    })
  })

  describe('clearVerificationState', () => {
    it('clears verification token and pending email', () => {
      store.verificationToken = 'v-token'
      store.pendingEmail = 'test@test.com'

      store.clearVerificationState()

      expect(store.verificationToken).toBe('')
      expect(store.pendingEmail).toBe('')
    })
  })

  describe('logout', () => {
    it('clears all state and session', () => {
      store.accessToken = 'tok'
      store.isAuthenticated = true
      store.user = { email: 'a@b.com' }

      store.logout()

      expect(store.isAuthenticated).toBe(false)
      expect(store.accessToken).toBe('')
      expect(store.user).toBeNull()
      expect(clearPlatformSession).toHaveBeenCalled()
    })
  })

  describe('hydrate', () => {
    it('restores state from localStorage session', () => {
      readPlatformSession.mockReturnValueOnce({
        accessToken: 'stored-acc',
        refreshToken: 'stored-ref',
        user: { role: 'admin', is_onboarded: true, profile_completed: true },
        verificationToken: '',
        pendingEmail: '',
      })

      store.hydrate()

      expect(store.accessToken).toBe('stored-acc')
      expect(store.isAuthenticated).toBe(true)
      expect(store.role).toBe('admin')
      expect(store.hasHydrated).toBe(true)
    })

    it('does not hydrate twice', () => {
      readPlatformSession.mockReturnValueOnce({
        accessToken: 'tok', refreshToken: 'ref', user: null,
        verificationToken: '', pendingEmail: '',
      })

      store.hydrate()
      store.hydrate()

      expect(readPlatformSession).toHaveBeenCalledTimes(1)
    })

    it('handles null user gracefully', () => {
      readPlatformSession.mockReturnValueOnce({
        accessToken: '', refreshToken: '', user: null,
        verificationToken: '', pendingEmail: '',
      })

      store.hydrate()

      expect(store.isAuthenticated).toBe(false)
      expect(store.role).toBe('')
    })
  })

  describe('refreshTokenAction', () => {
    it('returns error when no refresh token', async () => {
      store.refreshToken = ''

      const result = await store.refreshTokenAction()

      expect(result.success).toBe(false)
    })

    it('updates tokens on successful refresh', async () => {
      store.refreshToken = 'old-ref'
      mockRefresh.mockResolvedValueOnce({
        accessToken: 'new-acc',
        refreshToken: 'new-ref',
      })

      const result = await store.refreshTokenAction()

      expect(result.success).toBe(true)
      expect(store.accessToken).toBe('new-acc')
      expect(store.refreshToken).toBe('new-ref')
    })

    it('logs out on refresh failure', async () => {
      store.refreshToken = 'old-ref'
      store.isAuthenticated = true
      mockRefresh.mockRejectedValueOnce(new Error('expired'))

      const result = await store.refreshTokenAction()

      expect(result.success).toBe(false)
      expect(store.isAuthenticated).toBe(false)
    })

    it('uses error detail from response when present', async () => {
      store.refreshToken = 'old-ref'
      mockRefresh.mockRejectedValueOnce({
        response: { data: { detail: 'Refresh token expirado.' } },
      })

      const result = await store.refreshTokenAction()

      expect(result.success).toBe(false)
      expect(result.message).toBe('Refresh token expirado.')
    })
  })

  describe('uploadAvatar', () => {
    it('updates user data on successful avatar upload', async () => {
      mockRequest.mockResolvedValueOnce({
        data: { email: 'a@b.com', avatar: '/media/new.png' },
      })

      const result = await store.uploadAvatar(new Blob())

      expect(result.success).toBe(true)
      expect(store.user.avatar).toBe('/media/new.png')
    })

    it('sets error on upload failure', async () => {
      mockRequest.mockRejectedValueOnce({
        response: { data: { detail: 'Archivo inválido.' } },
      })

      const result = await store.uploadAvatar(new Blob())

      expect(result.success).toBe(false)
      expect(store.error).toBe('Archivo inválido.')
    })

    it('uses fallback message when upload error has no detail', async () => {
      mockRequest.mockRejectedValueOnce({})

      const result = await store.uploadAvatar(new Blob())

      expect(result.message).toBe('No pudimos actualizar tu avatar.')
    })
  })

  describe('updateProfile edge cases', () => {
    it('uses fallback message when error has no detail', async () => {
      mockPatch.mockRejectedValueOnce({})

      const result = await store.updateProfile({ first_name: 'X' })

      expect(result.message).toBe('No pudimos actualizar tu perfil.')
    })

    it('returns errors field when response contains validation errors', async () => {
      mockPatch.mockRejectedValueOnce({
        response: { data: { first_name: ['required'] } },
      })

      const result = await store.updateProfile({ first_name: '' })

      expect(result.errors).toEqual({ first_name: ['required'] })
    })
  })

  describe('fetchMe edge cases', () => {
    it('uses fallback message when fetchMe error has no detail', async () => {
      store.accessToken = 'tok'
      mockGet.mockRejectedValueOnce({})

      const result = await store.fetchMe()

      expect(result.message).toBe('No pudimos cargar tu perfil.')
    })
  })

  describe('applyVerificationState', () => {
    it('coerces null pendingEmail to empty string', () => {
      store.applyVerificationState('v-tok', null)

      expect(store.verificationToken).toBe('v-tok')
      expect(store.pendingEmail).toBe('')
    })

    it('uses provided pendingEmail when string is supplied', () => {
      store.applyVerificationState('v-tok', 'me@example.com')

      expect(store.pendingEmail).toBe('me@example.com')
    })
  })

  describe('applyAuthenticatedSession role fallback', () => {
    it('defaults role to empty string when user is undefined', () => {
      store.applyAuthenticatedSession({ access: 'a', refresh: 'r' }, undefined)

      expect(store.role).toBe('')
      expect(store.isOnboarded).toBe(false)
      expect(store.profileCompleted).toBe(false)
    })
  })

  describe('exchangeImpersonationCode', () => {
    it('returns error when code is missing', async () => {
      const result = await store.exchangeImpersonationCode('')
      expect(result.success).toBe(false)
      expect(mockPost).not.toHaveBeenCalled()
    })

    it('posts the code and applies the session on success', async () => {
      mockPost.mockResolvedValueOnce({ data: { access: 'a', refresh: 'r' } })
      const result = await store.exchangeImpersonationCode('xyz')
      expect(mockPost).toHaveBeenCalledWith(
        'impersonation/exchange/',
        { code: 'xyz' },
        { skipAuth: true, skipRefresh: true },
      )
      expect(result.success).toBe(true)
      expect(store.accessToken).toBe('a')
      expect(store.isAuthenticated).toBe(true)
    })

    it('returns the error detail when the exchange fails', async () => {
      mockPost.mockRejectedValueOnce({ response: { data: { detail: 'Código inválido o expirado.' } } })
      const result = await store.exchangeImpersonationCode('xyz')
      expect(result.success).toBe(false)
      expect(result.message).toBe('Código inválido o expirado.')
    })
  })
})
