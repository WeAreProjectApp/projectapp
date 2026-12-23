import { setActivePinia, createPinia } from 'pinia'
import { usePlatformDataModelStore } from '../../stores/platform-data-model'

jest.mock('../../composables/usePlatformApi', () => {
  const mockGet = jest.fn()
  const mockPost = jest.fn()
  return {
    usePlatformApi: () => ({
      get: mockGet,
      post: mockPost,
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
  }
})

const {
  __mockGet: mockGet,
  __mockPost: mockPost,
} = require('../../composables/usePlatformApi')

describe('usePlatformDataModelStore', () => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = usePlatformDataModelStore()
    jest.clearAllMocks()
  })

  // =========================================================================
  // entityCount getter
  // =========================================================================

  it('entityCount returns zero when entities is empty', () => {
    store.entities = []
    expect(store.entityCount).toBe(0)
  })

  it('entityCount returns length of entities array', () => {
    store.entities = [{ id: 1 }, { id: 2 }, { id: 3 }]
    expect(store.entityCount).toBe(3)
  })

  // =========================================================================
  // fetchEntities
  // =========================================================================

  it('fetchEntities sets projectId', async () => {
    mockGet.mockResolvedValueOnce({ data: [] })
    await store.fetchEntities(7)
    expect(store.projectId).toBe(7)
  })

  it('fetchEntities calls correct endpoint', async () => {
    mockGet.mockResolvedValueOnce({ data: [] })
    await store.fetchEntities(5)
    expect(mockGet).toHaveBeenCalledWith('projects/5/data-model-entities/')
  })

  it('fetchEntities populates entities on success', async () => {
    const fakeEntities = [{ id: 1, name: 'User' }, { id: 2, name: 'Order' }]
    mockGet.mockResolvedValueOnce({ data: fakeEntities })
    await store.fetchEntities(1)
    expect(store.entities).toEqual(fakeEntities)
  })

  it('fetchEntities returns success true on success', async () => {
    mockGet.mockResolvedValueOnce({ data: [] })
    const result = await store.fetchEntities(1)
    expect(result.success).toBe(true)
  })

  it('fetchEntities sets isLoading to false after success', async () => {
    mockGet.mockResolvedValueOnce({ data: [] })
    await store.fetchEntities(1)
    expect(store.isLoading).toBe(false)
  })

  it('fetchEntities clears error before fetching', async () => {
    store.error = 'old error'
    mockGet.mockResolvedValueOnce({ data: [] })
    await store.fetchEntities(1)
    expect(store.error).toBe('')
  })

  it('fetchEntities sets error message on failure', async () => {
    mockGet.mockRejectedValueOnce({
      response: { data: { detail: 'No autorizado' } },
    })
    await store.fetchEntities(1)
    expect(store.error).toBe('No autorizado')
  })

  it('fetchEntities marks the failure and leaves the words to the page when no detail', async () => {
    // Bug caught: without a reason, the page reads the failure as a project that has no model.
    mockGet.mockRejectedValueOnce({})
    await store.fetchEntities(1)
    expect(store.loadFailed).toBe(true)
    expect(store.error).toBe('')
  })

  it('fetchEntities marks the failure when response has no data', async () => {
    mockGet.mockRejectedValueOnce({ response: {} })
    const result = await store.fetchEntities(1)
    expect(result).toEqual({ success: false, message: '' })
    expect(store.loadFailed).toBe(true)
  })

  it('fetchEntities forgets the failure when it is tried again', async () => {
    store.loadFailed = true
    mockGet.mockResolvedValueOnce({ data: [] })
    await store.fetchEntities(1)
    expect(store.loadFailed).toBe(false)
  })

  it('fetchEntities returns success false on failure', async () => {
    mockGet.mockRejectedValueOnce({})
    const result = await store.fetchEntities(1)
    expect(result.success).toBe(false)
  })

  it('fetchEntities leaves entities unchanged on failure', async () => {
    store.entities = [{ id: 99, name: 'Existing' }]
    mockGet.mockRejectedValueOnce({})
    await store.fetchEntities(1)
    expect(store.entities).toEqual([{ id: 99, name: 'Existing' }])
  })

  it('fetchEntities sets isLoading to false after failure', async () => {
    mockGet.mockRejectedValueOnce({})
    await store.fetchEntities(1)
    expect(store.isLoading).toBe(false)
  })

  it('fetchEntities ignores the model of a project that is no longer open', async () => {
    // Bug caught: the answer of the previous project arrives late and fills the table of this one.
    let answerFirst
    mockGet
      .mockImplementationOnce(() => new Promise((resolve) => { answerFirst = resolve }))
      .mockResolvedValueOnce({ data: [{ id: 2, name: 'Order' }] })
    const first = store.fetchEntities('1')
    await store.fetchEntities('2')

    answerFirst({ data: [{ id: 1, name: 'User' }] })
    await first

    expect(store.entities).toEqual([{ id: 2, name: 'Order' }])
  })

  it('fetchEntities keeps waiting for the open project when the previous one fails', async () => {
    // Bug caught: the failure of the previous project replaces the page of this one.
    let failFirst
    mockGet
      .mockImplementationOnce(() => new Promise((_resolve, reject) => { failFirst = reject }))
      .mockImplementationOnce(() => new Promise(() => {}))
    const first = store.fetchEntities('1')
    store.fetchEntities('2')

    failFirst({ response: { data: { detail: 'No encontrado.' } } })
    await first

    expect(store.error).toBe('')
    expect(store.loadFailed).toBe(false)
    expect(store.isLoading).toBe(true)
  })

  // =========================================================================
  // uploadEntities
  // =========================================================================

  it('uploadEntities calls correct endpoint with payload', async () => {
    const payload = { entities: [{ name: 'User' }] }
    mockPost.mockResolvedValueOnce({ data: [{ id: 1, name: 'User' }] })
    await store.uploadEntities(3, payload)
    expect(mockPost).toHaveBeenCalledWith('projects/3/data-model-entities/', payload)
  })

  it('uploadEntities updates entities with response data on success', async () => {
    const returned = [{ id: 1, name: 'User' }]
    mockPost.mockResolvedValueOnce({ data: returned })
    await store.uploadEntities(3, { entities: [{ name: 'User' }] })
    expect(store.entities).toEqual(returned)
  })

  it('uploadEntities returns success true on success', async () => {
    mockPost.mockResolvedValueOnce({ data: [] })
    const result = await store.uploadEntities(3, { entities: [] })
    expect(result.success).toBe(true)
  })

  it('uploadEntities sets isUploading to false after success', async () => {
    mockPost.mockResolvedValueOnce({ data: [] })
    await store.uploadEntities(3, { entities: [] })
    expect(store.isUploading).toBe(false)
  })

  it('uploadEntities clears error before uploading', async () => {
    store.error = 'previous error'
    mockPost.mockResolvedValueOnce({ data: [] })
    await store.uploadEntities(3, { entities: [] })
    expect(store.error).toBe('')
  })

  it('uploadEntities answers the reason of a failure and leaves the page in place', async () => {
    // Bug caught: a failed upload replaced the whole page, form included, with its error.
    mockPost.mockRejectedValueOnce({
      response: { data: { detail: 'Solo administradores' } },
    })
    const result = await store.uploadEntities(3, { entities: [] })
    expect(result.message).toBe('Solo administradores')
    expect(store.error).toBe('')
  })

  it('uploadEntities says which entity the server rejected', async () => {
    mockPost.mockRejectedValueOnce({
      response: { data: { entities: { 1: { keyFields: ['No es una cadena válida.'] } } } },
    })
    const result = await store.uploadEntities(3, { entities: [{ name: 'User' }, { name: 'Order', keyFields: ['id'] }] })
    expect(result).toMatchObject({ success: false, number: 2, field: 'keyFields', message: 'No es una cadena válida.' })
  })

  // Bug caught: a refusal of the whole file is pinned on an entity number that does not exist.
  it('uploadEntities names no entity when the server refuses the whole list', async () => {
    mockPost.mockRejectedValueOnce({
      response: { data: { entities: { non_field_errors: ['Esta lista no puede estar vacía.'] } } },
    })
    const result = await store.uploadEntities(3, { entities: [] })
    expect(result.success).toBe(false)
    expect(result.number).toBeUndefined()
  })

  it('uploadEntities leaves alone the table of a project opened meanwhile', async () => {
    let answerUpload
    mockPost.mockImplementationOnce(() => new Promise((resolve) => { answerUpload = resolve }))
    mockGet.mockResolvedValueOnce({ data: [{ id: 2, name: 'Order' }] })
    store.projectId = '1'
    const upload = store.uploadEntities('1', { entities: [{ name: 'User' }] })
    await store.fetchEntities('2')

    answerUpload({ data: [{ id: 1, name: 'User' }] })
    await upload

    expect(store.entities).toEqual([{ id: 2, name: 'Order' }])
  })

  it('uploadEntities leaves the words to the page when no detail', async () => {
    mockPost.mockRejectedValueOnce({})
    const result = await store.uploadEntities(3, { entities: [] })
    expect(result).toEqual({ success: false, message: '' })
  })

  it('uploadEntities leaves the words to the page when response has no data', async () => {
    mockPost.mockRejectedValueOnce({ response: {} })
    const result = await store.uploadEntities(3, { entities: [] })
    expect(result).toEqual({ success: false, message: '' })
  })

  it('uploadEntities returns success false on failure', async () => {
    mockPost.mockRejectedValueOnce({})
    const result = await store.uploadEntities(3, { entities: [] })
    expect(result.success).toBe(false)
  })

  it('uploadEntities sets isUploading to false after failure', async () => {
    mockPost.mockRejectedValueOnce({})
    await store.uploadEntities(3, { entities: [] })
    expect(store.isUploading).toBe(false)
  })

  // =========================================================================
  // fetchTemplate
  // =========================================================================

  it('fetchTemplate calls correct endpoint', async () => {
    mockGet.mockResolvedValueOnce({ data: { entities: [] } })
    await store.fetchTemplate(4)
    expect(mockGet).toHaveBeenCalledWith('projects/4/data-model-entities/template/')
  })

  it('fetchTemplate returns success true with data on success', async () => {
    const template = { entities: [{ name: 'ExampleEntity' }] }
    mockGet.mockResolvedValueOnce({ data: template })
    const result = await store.fetchTemplate(4)
    expect(result.success).toBe(true)
    expect(result.data).toEqual(template)
  })

  it('fetchTemplate returns success false on failure', async () => {
    mockGet.mockRejectedValueOnce(new Error('network'))
    const result = await store.fetchTemplate(4)
    expect(result.success).toBe(false)
  })
})
