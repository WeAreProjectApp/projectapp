/**
 * The lists of a project page: resources, bugs and change requests.
 *
 * Covers: going from one project to another never shows the previous one's
 * rows, neither while the new list loads, nor if it fails, nor if the old
 * answer arrives late.
 */
import { createPinia, setActivePinia } from 'pinia'
import { usePlatformBugReportsStore } from '../../stores/platform-bug-reports'
import { usePlatformChangeRequestsStore } from '../../stores/platform-change-requests'
import { usePlatformDeliverablesStore } from '../../stores/platform-deliverables'

const mockGet = jest.fn()
jest.mock('../../composables/usePlatformApi', () => ({
  usePlatformApi: () => ({ get: (...args) => mockGet(...args) }),
}))

const LISTS = [
  ['resources', usePlatformDeliverablesStore, 'fetchDeliverables', 'deliverables'],
  ['bugs', usePlatformBugReportsStore, 'fetchBugReports', 'bugReports'],
  ['change requests', usePlatformChangeRequestsStore, 'fetchChangeRequests', 'changeRequests'],
]

/** An answer that arrives when the test says so. */
function heldAnswer() {
  const held = {}
  held.promise = new Promise((resolve, reject) => {
    held.give = (data) => resolve({ data })
    held.fail = reject
  })
  return held
}

describe.each(LISTS)('The %s of a project', (_name, useStore, fetchList, list) => {
  let store

  beforeEach(() => {
    setActivePinia(createPinia())
    store = useStore()
    mockGet.mockReset()
  })

  // Falla si, al pasar de un proyecto a otro, se ven como propios los del anterior.
  it('leaves the previous project out while the new one loads, and if it fails', async () => {
    mockGet.mockResolvedValueOnce({ data: [{ id: 1 }] })
    await store[fetchList](10)
    const next = heldAnswer()
    mockGet.mockReturnValueOnce(next.promise)

    const loading = store[fetchList](20)

    expect(store[list]).toEqual([])
    next.fail(new Error('network'))
    expect((await loading).success).toBe(false)
    expect(store[list]).toEqual([])
  })

  // Falla si la respuesta del proyecto que se dejó, al llegar tarde, reemplaza la del actual.
  it('ignores the late answer of the project left behind', async () => {
    const late = heldAnswer()
    mockGet.mockReturnValueOnce(late.promise).mockResolvedValueOnce({ data: [{ id: 2 }] })
    const leaving = store[fetchList](10)
    await store[fetchList](20)

    late.give([{ id: 1 }])

    expect(await leaving).toEqual({ success: false, stale: true })
    expect(store[list]).toEqual([{ id: 2 }])
    expect(store.isLoading).toBe(false)
  })

  // Falla si volver a cargar el mismo proyecto vacía la lista y hace parpadear la pantalla.
  it('keeps the rows while the same project loads again', async () => {
    mockGet.mockResolvedValueOnce({ data: [{ id: 1 }] })
    await store[fetchList](10)
    const again = heldAnswer()
    mockGet.mockReturnValueOnce(again.promise)

    const loading = store[fetchList]('10')

    expect(store[list]).toEqual([{ id: 1 }])
    again.give([{ id: 1 }, { id: 3 }])
    await loading
    expect(store[list]).toEqual([{ id: 1 }, { id: 3 }])
  })
})
