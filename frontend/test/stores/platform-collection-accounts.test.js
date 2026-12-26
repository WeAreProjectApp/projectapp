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
  const mockPost = jest.fn()
  const mockPatch = jest.fn()
  return {
    usePlatformApi: () => ({
      get: mockGet,
      post: mockPost,
      patch: mockPatch,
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
    __mockPost: mockPost,
    __mockPatch: mockPatch,
  }
})

const {
  __mockGet: mockGet,
  __mockPost: mockPost,
  __mockPatch: mockPatch,
} = require('../../composables/usePlatformApi')

describe('usePlatformCollectionAccountsStore', () => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = usePlatformCollectionAccountsStore()
    jest.clearAllMocks()
  })

  it('fetchList stores response data on success', async () => {
    mockGet.mockResolvedValueOnce({ data: [{ id: 1, title: 'A' }] })
    const result = await store.fetchList({ project_id: 5 })
    expect(result.success).toBe(true)
    expect(mockGet).toHaveBeenCalledWith('collection-accounts/', { params: { project_id: 5 } })
    expect(store.accounts).toEqual([{ id: 1, title: 'A' }])
  })

  it('fetchList returns failure with message on error', async () => {
    mockGet.mockRejectedValueOnce({ response: { data: { detail: 'bad' } } })
    const result = await store.fetchList()
    expect(result.success).toBe(false)
    expect(result.message).toBe('bad')
  })

  it('fetchByProject passes deliverable_id in params', async () => {
    mockGet.mockResolvedValueOnce({ data: [] })
    await store.fetchByProject(3, 99)
    expect(mockGet).toHaveBeenCalledWith('projects/3/collection-accounts/', {
      params: { deliverable_id: 99 },
    })
  })

  it('fetchByProject omits deliverable_id when null', async () => {
    mockGet.mockResolvedValueOnce({ data: [{ id: 1 }] })
    await store.fetchByProject(3, null)
    expect(mockGet).toHaveBeenCalledWith('projects/3/collection-accounts/', { params: {} })
  })

  it('fetchDetail sets currentAccount', async () => {
    mockGet.mockResolvedValueOnce({ data: { id: 7 } })
    const result = await store.fetchDetail(7)
    expect(result.success).toBe(true)
    expect(store.currentAccount).toEqual({ id: 7 })
  })

  it('create sets currentAccount from response', async () => {
    mockPost.mockResolvedValueOnce({ data: { id: 2 } })
    const result = await store.create({ title: 'x' })
    expect(result.success).toBe(true)
    expect(mockPost).toHaveBeenCalledWith('collection-accounts/', { title: 'x' })
  })

  it('create uses string message when detail is missing', async () => {
    mockPost.mockRejectedValueOnce({ response: { data: { field: ['x'] } } })
    const result = await store.create({})
    expect(result.success).toBe(false)
    expect(store.error).toBe('Could not create.')
  })

  it('update patches account', async () => {
    mockPatch.mockResolvedValueOnce({ data: { id: 1, status: 'draft' } })
    const result = await store.update(1, { status: 'draft' })
    expect(result.success).toBe(true)
    expect(store.currentAccount).toEqual({ id: 1, status: 'draft' })
  })

  it('update returns errors object on failure', async () => {
    mockPatch.mockRejectedValueOnce({ response: { data: { detail: 'nope' } } })
    const result = await store.update(1, {})
    expect(result.success).toBe(false)
    expect(result.errors).toEqual({ detail: 'nope' })
  })

  it('issue calls post endpoint', async () => {
    mockPost.mockResolvedValueOnce({ data: { id: 1, commercial_status: 'issued' } })
    const result = await store.issue(1)
    expect(result.success).toBe(true)
    expect(mockPost).toHaveBeenCalledWith('collection-accounts/1/issue/')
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

  it('fetchByProject returns failure on error', async () => {
    mockGet.mockRejectedValueOnce({ response: { data: { detail: 'proj' } } })
    const result = await store.fetchByProject(1)
    expect(result.success).toBe(false)
  })

  it('fetchDetail returns failure on error', async () => {
    mockGet.mockRejectedValueOnce({ response: { data: { detail: 'nf' } } })
    const result = await store.fetchDetail(1)
    expect(result.success).toBe(false)
  })

  it('issue returns failure on error', async () => {
    mockPost.mockRejectedValueOnce({ response: { data: { detail: 'iss' } } })
    const result = await store.issue(1)
    expect(result.success).toBe(false)
  })

  describe('error fallback messages', () => {
    it('fetchList uses fallback when detail is absent', async () => {
      mockGet.mockRejectedValueOnce(new Error('network'))
      const result = await store.fetchList()
      expect(result.success).toBe(false)
      expect(result.message).toBe('Could not load collection accounts.')
    })

    it('fetchByProject uses fallback when detail is absent', async () => {
      mockGet.mockRejectedValueOnce(new Error('network'))
      const result = await store.fetchByProject(1)
      expect(result.success).toBe(false)
      expect(result.message).toBe('Could not load collection accounts for this project.')
    })

    it('fetchDetail uses fallback when detail is absent', async () => {
      mockGet.mockRejectedValueOnce(new Error('network'))
      const result = await store.fetchDetail(1)
      expect(result.success).toBe(false)
      expect(result.message).toBe('Could not load document.')
    })

    it('create uses fallback string when response has no data', async () => {
      mockPost.mockRejectedValueOnce(new Error('network'))
      const result = await store.create({})
      expect(result.success).toBe(false)
      expect(store.error).toBe('Could not create.')
    })

    it('create uses detail string when detail is present', async () => {
      mockPost.mockRejectedValueOnce({ response: { data: { detail: 'Conflict.' } } })
      const result = await store.create({})
      expect(result.success).toBe(false)
      expect(store.error).toBe('Conflict.')
    })

    it('update uses fallback when detail is absent', async () => {
      mockPatch.mockRejectedValueOnce(new Error('network'))
      const result = await store.update(1, {})
      expect(result.success).toBe(false)
      expect(store.error).toBe('Could not update.')
    })

    it('issue uses fallback when detail is absent', async () => {
      mockPost.mockRejectedValueOnce(new Error('network'))
      const result = await store.issue(1)
      expect(result.success).toBe(false)
      expect(result.message).toBe('Could not issue document.')
    })

    it('downloadPdf uses fallback when detail is absent', async () => {
      mockGet.mockRejectedValueOnce(new Error('network'))
      const result = await store.downloadPdf(1)
      expect(result.success).toBe(false)
      expect(result.message).toBe('PDF download failed.')
    })
  })

  it('fetchList uses fallback message when error has no detail', async () => {
    mockGet.mockRejectedValueOnce({})
    const result = await store.fetchList()
    expect(result.message).toBe('Could not load collection accounts.')
  })

  it('fetchByProject uses fallback message when error has no detail', async () => {
    mockGet.mockRejectedValueOnce({})
    const result = await store.fetchByProject(1, 2)
    expect(result.message).toBe('Could not load collection accounts for this project.')
  })

  it('fetchDetail uses fallback message when error has no detail', async () => {
    mockGet.mockRejectedValueOnce({})
    const result = await store.fetchDetail(1)
    expect(result.message).toBe('Could not load document.')
  })

  it('create uses fallback message when error has no response', async () => {
    mockPost.mockRejectedValueOnce({})
    const result = await store.create({})
    expect(store.error).toBe('Could not create.')
    expect(result.success).toBe(false)
  })

  it('create accepts string detail from response data', async () => {
    mockPost.mockRejectedValueOnce({ response: { data: { detail: 'Server rejected payload.' } } })
    const result = await store.create({})
    expect(store.error).toBe('Server rejected payload.')
    expect(result.success).toBe(false)
  })

  it('update uses fallback message when error has no detail', async () => {
    mockPatch.mockRejectedValueOnce({})
    const result = await store.update(1, {})
    expect(store.error).toBe('Could not update.')
    expect(result.success).toBe(false)
  })

  it('issue uses fallback message when error has no detail', async () => {
    mockPost.mockRejectedValueOnce({})
    const result = await store.issue(1)
    expect(result.message).toBe('Could not issue document.')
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
