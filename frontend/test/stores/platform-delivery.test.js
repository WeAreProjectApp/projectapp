import { setActivePinia, createPinia } from 'pinia'
import { usePlatformDeliveryStore } from '../../stores/platform-delivery'

jest.mock('../../composables/usePlatformApi', () => ({ usePlatformApi: jest.fn() }))
const { usePlatformApi } = require('../../composables/usePlatformApi')
const createWorkspace = (overrides = {}) => ({ project: { id: 7, name: 'Client project' }, version: 4, is_admin: true, contracts: [], scopes: [], ...overrides })

describe('Platform delivery actions', () => {
  let api
  let store
  beforeEach(() => {
    setActivePinia(createPinia())
    jest.useFakeTimers()
    jest.setSystemTime(new Date('2026-10-01T12:00:00Z'))
    api = { get: jest.fn(), request: jest.fn() }
    usePlatformApi.mockReturnValue(api)
    store = usePlatformDeliveryStore()
    store.projectId = 7
    store.workspace = createWorkspace()
  })
  afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks() })

  it('loads the hierarchy for the selected project', async () => {
    const data = createWorkspace({ contracts: [{ id: 3, title: 'Contract' }] })
    api.get.mockResolvedValue({ data })
    await store.fetchDelivery(7)
    expect(store.contracts).toEqual(data.contracts)
    expect(store.isLoading).toBe(false)
  })

  it('clears another project before a failed navigation', async () => {
    api.get.mockRejectedValue({ response: { status: 403, data: { detail: 'Forbidden' } } })
    await store.fetchDelivery(8)
    expect(store.workspace).toBeNull()
    expect(store.error).toBe('Forbidden')
  })

  it('uses the current version when publishing a stage', async () => {
    api.request.mockResolvedValue({ data: createWorkspace({ version: 5 }) })
    await store.publishStage(11)
    expect(api.request).toHaveBeenCalledWith(expect.objectContaining({ url: 'projects/7/delivery/stages/11/publish/', data: expect.objectContaining({ expected_version: 4, request_id: expect.any(String) }) }))
    expect(store.version).toBe(5)
  })

  it('preserves the retry identifier after a lost response', async () => {
    api.request.mockRejectedValueOnce(new Error('Connection lost')).mockResolvedValueOnce({ data: createWorkspace({ version: 5 }) })
    await store.publishStage(11)
    await store.publishStage(11)
    expect(api.request.mock.calls[1][0].data.request_id).toBe(api.request.mock.calls[0][0].data.request_id)
  })

  it('keeps the reviewed content after a stale version response', async () => {
    api.request.mockRejectedValue({ response: { status: 409, data: { detail: 'Version changed', code: 'version_conflict' } } })
    const result = await store.reviewStage(11, { decisions: [{ requirement_id: 20, version: 2, decision: 'approved' }] })
    expect(result.status).toBe(409)
    expect(store.hasConflict).toBe(true)
    expect(store.version).toBe(4)
  })

  it('leaves saved content intact during import preview', async () => {
    const payload = { schema_version: 1, scopes: [] }
    api.request.mockResolvedValue({ data: { valid: true, summary: { stages: 2 }, payload } })
    const result = await store.previewImport(payload)
    expect(result.data.valid).toBe(true)
    expect(store.workspace).toEqual(createWorkspace())
  })

  it('applies a reviewed import into the hierarchy', async () => {
    const payload = { schema_version: 1, scopes: [{ key: 'scope-new' }] }
    api.request.mockResolvedValue({ data: createWorkspace({ version: 5, scopes: [{ id: 2, title: 'Draft scope', phases: [] }] }) })
    await store.applyImport(payload)
    expect(store.scopes[0].title).toBe('Draft scope')
    expect(api.request.mock.calls[0][0].data.payload).toEqual(payload)
  })

  it('sends external signature evidence as multipart data', async () => {
    const evidence = new FormData()
    evidence.set('file', new File(['%PDF'], 'signed.pdf', { type: 'application/pdf', lastModified: 1 }))
    evidence.set('signer_name', 'Client signer')
    api.request.mockResolvedValue({ data: createWorkspace({ version: 5 }) })
    await store.recordExternalSignature('contracts', 3, evidence)
    const request = api.request.mock.calls[0][0]
    expect(request.data.get('expected_version')).toBe('4')
    expect(request.data.get('file').name).toBe('signed.pdf')
    expect(request.headers['Content-Type']).toBe('multipart/form-data')
  })

  it('sends the reported requirements with optional documents', async () => {
    api.request.mockResolvedValue({ data: createWorkspace({ version: 5 }) })
    await store.sendMessage({ level: 'stage', target_id: 11, requirement_ids: [20], message: 'Please test again', document_ids: [8] })
    expect(api.request.mock.calls[0][0].data).toEqual(expect.objectContaining({ target_id: 11, requirement_ids: [20], document_ids: [8], message: 'Please test again' }))
  })

  it('loads document sources scoped to the project', async () => {
    api.get.mockResolvedValue({ data: { documents: [{ id: 8, title: 'Contract PDF' }], proposal_documents: [{ id: 9, title: 'Proposal contract' }] } })
    await store.fetchDocumentOptions()
    expect(store.documentOptions[0].title).toBe('Contract PDF')
    expect(store.proposalDocumentOptions[0].title).toBe('Proposal contract')
  })

  it('leaves the hierarchy unchanged when retaining prompt sources', async () => {
    api.request.mockResolvedValue({ data: { id: 'retained-context', complete: true } })
    const result = await store.preparePrompt({ mode: 'guides', contract_id: 3 })
    expect(result.data.id).toBe('retained-context')
    expect(store.workspace).toEqual(createWorkspace())
  })

  it('loads a retained source context independently of the hierarchy', async () => {
    api.get.mockResolvedValue({ data: { id: 'retained-context', sources: [{ title: 'Signed source' }] } })
    const result = await store.fetchPromptContext('retained-context')
    expect(result.data.sources[0].title).toBe('Signed source')
    expect(api.get).toHaveBeenCalledWith('projects/7/delivery/prompt/retained-context/')
    expect(store.workspace).toEqual(createWorkspace())
  })

  // Detecta que lo escrito sobre un caso se pierda al cerrarlo o al leer otra vez la página.
  it('keeps the words about a case until they are sent', async () => {
    store.caseDraft(20).message = 'No dice cuánto dura.'
    api.get.mockResolvedValue({ data: createWorkspace({ version: 6 }) })
    await store.fetchDelivery(7)
    expect(store.caseDraft(20).message).toBe('No dice cuánto dura.')
  })

  // Detecta que responder un caso descargue o reemplace todo lo demás, o que conserve un borrador ya enviado.
  it('answers one case and keeps the rest of the page', async () => {
    Object.assign(store.caseDraft(20), { decision: 'objected', message: '  Falta el plazo.  ', seen: { version: 2, edition: 3 } })
    store.workspace = createWorkspace({ contracts: [{ id: 3 }] })
    api.request.mockResolvedValue({ data: { version: 5, result: { cases: [{ requirement_id: 20, status: 'objected' }] } } })
    const result = await store.answerCase({ stage_id: 11, requirement_id: 20 }, store.caseDraft(20))
    expect(api.request.mock.calls[0][0]).toMatchObject({ url: 'projects/7/delivery/stages/11/review/', data: {
      expected_version: 4, decisions: [{ requirement_id: 20, version: 2, edition: 3, decision: 'objected', message: 'Falta el plazo.' }] } })
    expect(result.data.result.cases[0].status).toBe('objected')
    expect(store.workspace).toEqual(createWorkspace({ contracts: [{ id: 3 }], version: 5 }))
    expect(api.get).not.toHaveBeenCalled()
    expect(store.caseDrafts).toEqual({})
  })

  it('approves without the words of another choice', async () => {
    api.request.mockResolvedValue({ data: { version: 5, result: { cases: [] } } })
    await store.answerCase({ stage_id: 11, requirement_id: 20 }, { decision: 'approved', message: 'Falta el plazo.', seen: { version: 2, edition: 3 } })
    expect(api.request.mock.calls[0][0].data.decisions[0]).toMatchObject({ decision: 'approved', message: '' })
  })

  // Detecta que el cambio de un solo caso se anuncie como si toda la página estuviera desactualizada.
  it('a case that changed does not ask to load the whole page again', async () => {
    store.caseDraft(20).message = 'Falta el plazo.'
    api.request.mockRejectedValue({ response: { status: 409, data: { detail: 'El equipo cambió este caso.', code: 'case_changed' } } })
    const result = await store.answerCase({ stage_id: 11, requirement_id: 20 }, { ...store.caseDraft(20), decision: 'objected' })
    expect(result.code).toBe('case_changed')
    expect(store.hasConflict).toBe(false)
    expect(store.caseDraft(20).message).toBe('Falta el plazo.')
  })

  // Detecta que una respuesta que sólo trae su resultado deje la página sin contratos ni alcances.
  it('reads the page again when an action answers only with its result', async () => {
    api.request.mockResolvedValue({ data: { version: 5, result: { cases: [] } } })
    api.get.mockResolvedValue({ data: createWorkspace({ version: 5, contracts: [{ id: 3 }] }) })
    await store.recordHistoricalApprovals(11, { decisions: [] })
    expect(store.version).toBe(5)
    expect(store.contracts).toEqual([{ id: 3 }])
  })

  it('preserves the hierarchy when previewing a response', async () => {
    api.request.mockResolvedValue({ data: { valid: true, response_text: 'We will attend the request.' } })
    await store.previewReply({ context_id: 'retained-context', response_text: 'We will attend the request.' })
    expect(store.workspace).toEqual(createWorkspace())
    expect(api.request.mock.calls[0][0].url).toBe('projects/7/delivery/reply/preview/')
  })
})
