/**
 * Portal notifications page and the unread counter of the menu.
 *
 * The menu starts the counter and stays on screen while the pages change, so a
 * page has no say in when it stops.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import NotificationsPage from '../../pages/platform/notifications.vue'
import { usePlatformNotificationsStore } from '../../stores/platform-notifications'

const mockGet = jest.fn()
jest.mock('../../composables/usePlatformApi', () => ({
  usePlatformApi: () => ({ get: (...args) => mockGet(...args) }),
}))
jest.mock('../../composables/usePageEntrance', () => ({ usePageEntrance: jest.fn() }))

global.definePageMeta = jest.fn()
global.useLocalePath = () => (path) => path

describe('Portal notifications page', () => {
  let menuCounter

  beforeEach(() => {
    jest.useFakeTimers()
    setActivePinia(createPinia())
    menuCounter = usePlatformNotificationsStore()
  })

  afterEach(() => {
    menuCounter.stopPolling()
    jest.useRealTimers()
  })

  // Falla si, al salir de la página, el contador del menú queda quieto hasta recargar.
  it('leaves the unread counter of the menu running when it closes', async () => {
    let unread = 1
    mockGet.mockImplementation(async (url) => ({
      data: url === 'notifications/' ? [] : { count: unread },
    }))
    menuCounter.startPolling(30000)
    const page = mount(NotificationsPage, { global: { stubs: { BaseAlert: true } } })
    await flushPromises()
    expect(menuCounter.unreadCount).toBe(1)

    page.unmount()
    unread = 4
    jest.advanceTimersByTime(30000)
    await flushPromises()

    expect(menuCounter.unreadCount).toBe(4)
  })
})
