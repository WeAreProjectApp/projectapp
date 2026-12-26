import { createPinia, setActivePinia } from 'pinia'
import { flushPromises } from '@vue/test-utils'
import { usePlatformChatbotStore } from '~/stores/platform-chatbot'
import { usePlatformApi } from '~/composables/usePlatformApi'

jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: jest.fn() }))

const enabled = { chatbot: { enabled: true, available: true, voice_available: false }, quota: { limit: 20, used: 1, remaining: 19 } }
let api
beforeEach(() => {
  setActivePinia(createPinia())
  api = { get: jest.fn().mockResolvedValue({ data: enabled }), post: jest.fn(), delete: jest.fn().mockResolvedValue({}) }
  usePlatformApi.mockReturnValue(api)
  Object.defineProperty(global.crypto, 'randomUUID', { configurable: true, value: jest.fn(() => '10000000-0000-4000-8000-000000000001') })
})

test('capability refresh preserves the shared remaining allowance', async () => {
  const store = usePlatformChatbotStore()

  await store.refreshCapabilities()

  expect(store.quota.remaining).toBe(19)
  expect(api.get).toHaveBeenCalledWith('/api/platform/ai/capabilities/', { baseURL: '' })
})

test('disabled capability stops conversation loading', async () => {
  api.get.mockResolvedValue({ data: { chatbot: { enabled: false, available: false } } })
  const store = usePlatformChatbotStore()

  await store.initialize()

  expect(store.enabled).toBe(false)
  expect(api.get).toHaveBeenCalledTimes(1)
})

test('account switch discards a late private conversation response', async () => {
  let finish
  api.get.mockReturnValue(new Promise((resolve) => { finish = resolve }))
  const store = usePlatformChatbotStore()
  store.bindActor('old-user')
  const loading = store.openConversation('old-conversation')

  store.bindActor('new-user')
  finish({ data: { conversation: { id: 'old-conversation' }, messages: [{ question: 'PRIVATE OLD ACCOUNT' }], quota: {} } })
  await loading

  expect(store.actorId).toBe('new-user')
  expect(store.messages).toEqual([])
  expect(store.conversation).toBeNull()
})

test('late capability response cannot restore a previous account', async () => {
  let finish
  api.get.mockReturnValue(new Promise((resolve) => { finish = resolve }))
  const store = usePlatformChatbotStore()
  store.bindActor('old-user')
  const loading = store.refreshCapabilities()

  store.bindActor('new-user')
  finish({ data: enabled })
  await loading

  expect(store.available).toBe(false)
  expect(store.quota).toBeNull()
})

test('technical retry preserves the logical request identifier', async () => {
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'chat', language: 'es' }
  api.post.mockRejectedValueOnce(new Error('network')).mockResolvedValueOnce({ data: { id: 'turn', status: 'ready', answer: { text: 'Respuesta' } } })

  await store.send('Estado del proyecto', 'es')
  await store.send('Estado del proyecto', 'es')

  expect(api.post.mock.calls[0][1].request_id).toBe(api.post.mock.calls[1][1].request_id)
  expect(store.messages).toHaveLength(1)
})

test('a dropped connection keeps the chat open with the unsent question', async () => {
  // Falla si un corte de red esconde el chat: la persona no ve ni el error ni lo que escribió.
  const store = usePlatformChatbotStore()
  await store.refreshCapabilities()
  store.conversation = { id: 'chat', language: 'es' }
  store.draft = 'Estado del proyecto'
  api.post.mockRejectedValue(new Error('Network Error'))
  api.get.mockRejectedValue(new Error('Network Error'))

  await store.send('Estado del proyecto', 'es')

  expect(store.enabled).toBe(true)
  expect(store.error).toBe(true)
  expect(store.draft).toBe('Estado del proyecto')
})

test('a refusal from the server closes the chat', async () => {
  // Falla si un cliente al que le quitaron el permiso sigue con el chat abierto.
  const store = usePlatformChatbotStore()
  await store.refreshCapabilities()
  api.get.mockRejectedValue({ response: { status: 403 } })

  await store.refreshCapabilities()

  expect(store.enabled).toBe(false)
})

test('opening a conversation releases the question it replaces', async () => {
  // Falla si una pregunta reemplazada a mitad de camino deja el chat deshabilitado hasta recargar.
  let finish
  api.post.mockReturnValue(new Promise((resolve) => { finish = resolve }))
  api.get.mockResolvedValue({ data: { conversation: { id: 'chat', project_id: 7 }, messages: [], quota: {}, next_before: null } })
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'chat', language: 'es' }
  const sending = store.send('Estado del proyecto', 'es')

  await store.openConversation('chat')
  finish({ data: { id: 'turn', status: 'ready' } })
  await sending

  expect(store.isSubmitting).toBe(false)
})

test('resuming the chat leaves a question on its way alone', async () => {
  // Falla si cerrar y abrir el chat mientras se envía pierde la respuesta que estaba por llegar.
  let finish
  api.post.mockReturnValue(new Promise((resolve) => { finish = resolve }))
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'chat', language: 'es' }
  const sending = store.send('Estado del proyecto', 'es')

  await store.resume()
  finish({ data: { id: 'turn', status: 'ready', answer: { text: 'Respuesta' } } })
  await sending

  expect(api.get).not.toHaveBeenCalledWith('/api/platform/chatbot/conversations/chat/', { baseURL: '' })
  expect(store.messages).toEqual([{ id: 'turn', status: 'ready', answer: { text: 'Respuesta' } }])
})

test('resuming the chat respects a conversation picked meanwhile', async () => {
  // Falla si abrir el chat vuelve solo a la conversación anterior cuando la persona ya eligió otra.
  const finish = {}
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'before' }
  api.get.mockImplementation((url) => new Promise((resolve) => { finish[url] = resolve }))
  const resuming = store.resume()
  const picking = store.openConversation('picked')

  finish['/api/platform/ai/capabilities/']({ data: enabled })
  await resuming
  finish['/api/platform/chatbot/conversations/picked/']({ data: { conversation: { id: 'picked', project_id: 7 }, messages: [], quota: {}, next_before: null } })
  await picking

  expect(store.conversation.id).toBe('picked')
  expect(store.isLoading).toBe(false)
})

test('asking an earlier question again keeps the one being typed', async () => {
  // Falla si «Reintentar» o «Consultar de nuevo» borra la pregunta que se estaba escribiendo.
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'chat', language: 'es' }
  store.draft = 'Otra pregunta a medias'
  api.post.mockResolvedValue({ data: { id: 'turn', status: 'ready' } })

  await store.send('Estado del proyecto', 'es')
  expect(store.draft).toBe('Otra pregunta a medias')

  await store.send('Otra pregunta a medias', 'es')
  expect(store.draft).toBe('')
})

test('dictated question includes the existing transcription receipt', async () => {
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'chat', language: 'es' }
  api.post.mockResolvedValue({ data: { id: 'turn', status: 'ready' } })

  await store.send('Estado del proyecto', 'es', 'dictation-id')

  expect(api.post).toHaveBeenCalledWith('/api/platform/chatbot/conversations/chat/messages/', expect.objectContaining({ transcription_id: 'dictation-id' }), { baseURL: '' })
})

test('deleting history does not reset the shared quota marker', async () => {
  const store = usePlatformChatbotStore()
  store.conversation = { id: 'chat' }
  store.conversations = [{ id: 'chat' }]
  store.quota = { remaining: 0, used: 20, limit: 20 }

  await store.removeConversation()

  expect(store.quota.remaining).toBe(0)
  expect(store.conversations).toEqual([])
})

test('switching project ignores an earlier conversation response', async () => {
  let finish
  api.get.mockReturnValue(new Promise((resolve) => { finish = resolve }))
  const store = usePlatformChatbotStore()
  const loading = store.openConversation('old-chat')

  store.newConversation(7)
  finish({ data: { conversation: { id: 'old-chat', project_id: 2 }, messages: [{ question: 'Old scope' }] } })
  await loading

  expect(store.selectedProjectId).toBe(7)
  expect(store.messages).toEqual([])
})

describe('while an answer is on its way', () => {
  const answered = { id: 'turn', status: 'ready', answer: { text: 'Respuesta' } }
  let store

  beforeEach(async () => {
    store = usePlatformChatbotStore()
    await store.refreshCapabilities()
    store.conversation = { id: 'chat', language: 'es' }
    store.messages = [{ id: 'turn', status: 'pending' }]
    api.get.mockReset()
    jest.useFakeTimers()
  })

  afterEach(() => { store.stopPolling(); jest.useRealTimers() })

  async function nextRead() {
    jest.advanceTimersByTime(1500)
    await flushPromises()
  }

  test.each([
    ['a dropped connection', new Error('Network Error')],
    ['a server that is restarting', { response: { status: 503 } }],
  ])('%s does not end the wait', async (_reason, failure) => {
    // Falla si 1 consulta caída deja el chat abierto, esperando para siempre y sin poder escribir.
    api.get.mockRejectedValueOnce(failure).mockResolvedValueOnce({ data: answered })

    store.poll('turn')
    await nextRead()
    expect(store.error).toBe(true)
    await nextRead()

    expect(store.error).toBe(false)
    expect(store.messages).toEqual([answered])
  })

  test.each([401, 403, 404])('a %i ends the wait', async (status) => {
    // Falla si se le sigue preguntando al servidor después de que dijo que no.
    api.get.mockRejectedValue({ response: { status } })

    store.poll('turn')
    await nextRead()
    await nextRead()

    expect(store.error).toBe(true)
    expect(api.get.mock.calls.filter(([url]) => url.endsWith('/messages/turn/'))).toHaveLength(1)
  })

  test.each([['the same one', 'chat'], ['another one', 'other']])('a conversation that does not load, %s, keeps the wait', async (_which, id) => {
    // Falla si abrir el chat sin red corta la espera: la respuesta está en el servidor y no aparece nunca.
    api.get.mockImplementation((url) => (url.endsWith('/messages/turn/')
      ? Promise.resolve({ data: answered }) : Promise.reject(new Error('Network Error'))))

    await store.openConversation(id)
    await nextRead()

    expect(store.messages).toEqual([answered])
  })

  test('the answer leaves the notice of another failure on screen', async () => {
    // Falla si la respuesta que llega tapa el aviso de que la conversación no se pudo borrar.
    api.delete.mockRejectedValue(new Error('Network Error'))
    api.get.mockResolvedValue({ data: answered })

    store.poll('turn')
    await store.removeConversation()
    await nextRead()

    expect(store.messages).toEqual([answered])
    expect(store.error).toBe(true)
  })
})
