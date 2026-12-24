import { setActivePinia, createPinia } from 'pinia'
import { usePlatformCollectionAccountsStore } from '../../stores/platform-collection-accounts'

jest.mock('../../utils/downloadFile', () => ({
  downloadBlob: jest.fn(),
  filenameFromDisposition: jest.requireActual('../../utils/downloadFile')
    .filenameFromDisposition,
}))

const { downloadBlob } = require('../../utils/downloadFile')

jest.mock('../../composables/usePlatformApi', () => {
  const mockGet = jest.fn()
  return {
    usePlatformApi: () => ({
      get: mockGet,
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
    __mockGet: mockGet,
  }
})

const { __mockGet: mockGet } = require('../../composables/usePlatformApi')

describe('usePlatformCollectionAccountsStore', () => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = usePlatformCollectionAccountsStore()
    jest.clearAllMocks()
  })

  it('downloadPdf saves the file under the name the backend sent', async () => {
    mockGet.mockResolvedValueOnce({
      data: new Blob(['p']),
      headers: { 'content-disposition': 'attachment; filename="PA-ACME-001.pdf"' },
    })

    const result = await store.downloadPdf(5, 'PA-ACME-001')

    expect(result.success).toBe(true)
    expect(mockGet).toHaveBeenCalledWith(
      'collection-accounts/5/pdf/',
      { responseType: 'blob' },
    )
    const [blob, filename] = downloadBlob.mock.calls.at(-1)
    expect(filename).toBe('PA-ACME-001.pdf')
    expect(blob.type).toBe('application/pdf')
  })

  it('downloadPdf falls back to the consecutivo when the header is not exposed', async () => {
    // CORS hides Content-Disposition unless the server allow-lists it, so the
    // consecutivo — not a generic "collection-account" — is the fallback.
    mockGet.mockResolvedValueOnce({ data: new Blob(['p']), headers: {} })

    await store.downloadPdf(5, 'PA-ACME-001')

    expect(downloadBlob.mock.calls.at(-1)[1]).toBe('PA-ACME-001.pdf')
  })

  it('downloadPdf returns failure on error', async () => {
    mockGet.mockRejectedValueOnce({ response: { data: { detail: 'pdf bad' } } })
    const result = await store.downloadPdf(1)
    expect(result.success).toBe(false)
    expect(result.message).toBe('pdf bad')
  })

  describe('error fallback messages', () => {
    it('downloadPdf uses fallback when detail is absent', async () => {
      mockGet.mockRejectedValueOnce(new Error('network'))
      const result = await store.downloadPdf(1)
      expect(result.success).toBe(false)
      expect(result.message).toBe('PDF download failed.')
    })
  })

  it('downloadPdf falls back to the account id when nothing names the file', async () => {
    mockGet.mockResolvedValueOnce({ data: new Blob(['p']), headers: {} })

    await store.downloadPdf(5)

    // Still identifiable — the old default named every file the same.
    expect(downloadBlob.mock.calls.at(-1)[1]).toBe('cuenta-de-cobro-5.pdf')
  })

  it('downloadPdf uses fallback message when error has no detail', async () => {
    mockGet.mockRejectedValueOnce({})
    const result = await store.downloadPdf(1)
    expect(result.message).toBe('PDF download failed.')
  })
})
