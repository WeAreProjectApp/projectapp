import { createPinia, setActivePinia } from 'pinia'

import { useFinancingAgreementsStore } from '../../stores/financing_agreements'
import { create_request, get_request, patch_request } from '../../stores/services/request_http'

jest.mock('../../stores/services/request_http', () => ({
  create_request: jest.fn(),
  get_request: jest.fn(),
  patch_request: jest.fn(),
}))

const semilla = () => ({ id: 7, number: 'OFIN-2026-007', client_full_name: 'Ana Semilla', status: 'ready' })
const brisa = () => ({ id: 8, number: 'OFIN-2026-008', client_full_name: 'Beto Brisa', status: 'draft' })

// Un pedido que contesta cuando la prueba lo dice.
function pending(request) {
  const waiting = {}
  request.mockImplementationOnce(() => new Promise((resolve) => {
    waiting.answer = (data) => resolve({ data })
  }))
  return waiting
}

describe('An agreement opened while another one is on its way', () => {
  let store

  beforeEach(() => {
    jest.clearAllMocks()
    setActivePinia(createPinia())
    store = useFinancingAgreementsStore()
  })

  // Falla si la respuesta del otrosí anterior, que llega tarde, saca de la pantalla el que se acaba de abrir.
  it('stays on screen when the one opened before it answers later', async () => {
    const first = pending(get_request)
    const second = pending(get_request)
    const reads = [store.fetchAgreement(7), store.fetchAgreement(8)]

    second.answer(brisa())
    await reads[1]
    first.answer(semilla())
    const late = await reads[0]

    expect(store.currentAgreement).toEqual(brisa())
    expect(late).toEqual({ success: true, data: semilla() })
  })

  // Falla si lo que contesta un guardado, un cambio de estado o un PDF firmado reemplaza al otrosí que se abrió mientras tanto.
  it.each([
    ['updateAgreement', patch_request, [7, { project_name: 'Portal' }]],
    ['runAction', create_request, [7, 'mark-ready']],
    ['uploadSigned', create_request, [7, new File(['%PDF-1.4'], 'firmado.pdf', { type: 'application/pdf' })]],
  ])('stays on screen when %s answers', async (action, request, args) => {
    store.currentAgreement = semilla()
    const change = pending(request)
    const saving = store[action](...args)

    store.currentAgreement = brisa()
    change.answer({ ...semilla(), status: 'active' })
    const result = await saving

    expect(store.currentAgreement).toEqual(brisa())
    expect(result).toEqual({ success: true, data: { ...semilla(), status: 'active' } })
  })

  // Falla si un otrosí que se estaba creando ocupa el lugar del que se abrió antes de que contestara.
  it('stays on screen when a new one is created', async () => {
    const creation = pending(create_request)
    const creating = store.createAgreement({ client_id: 3 })
    get_request.mockResolvedValueOnce({ data: brisa() })
    await store.fetchAgreement(8)

    creation.answer({ ...semilla(), id: 9 })
    await creating

    expect(store.currentAgreement).toEqual(brisa())
    expect(store.agreements.map((row) => row.id)).toEqual([9])
  })
})
