import { reactive, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import PlatformHelpHost from '../../components/platform/PlatformHelpHost.vue'
import { usePlatformAuthStore } from '../../stores/platform-auth'
import { usePlatformHelpStore } from '../../stores/platform-help'
import { usePlatformGuidedTour, visibleTourTarget } from '../../composables/usePlatformGuidedTour'

jest.mock('../../stores/platform-auth', () => ({ usePlatformAuthStore: jest.fn() }))
jest.mock('../../stores/platform-help', () => ({ usePlatformHelpStore: jest.fn() }))
jest.mock('../../composables/usePlatformGuidedTour', () => ({
  usePlatformGuidedTour: jest.fn(),
  visibleTourTarget: jest.fn(),
}))

const generalTour = { id: 11, context: 'general', status: '' }
const voiceTour = { id: 12, context: 'voice', status: '' }
const projectTour = { id: 13, context: 'project', status: '' }
const deliveryTour = { id: 14, context: 'delivery', status: '' }
const tokenOf = (claims) => `x.${btoa(JSON.stringify(claims))}.x`

function deferred() {
  let resolve
  const promise = new Promise((resolvePromise) => { resolve = resolvePromise })
  return { promise, resolve }
}

function restoreGlobal(name, value) {
  if (value === undefined) delete globalThis[name]
  else globalThis[name] = value
}

describe('PlatformHelpHost', () => {
  let wrapper
  let auth
  let store
  let guidedTour
  let help
  let route
  let originalUseRoute
  let originalUseI18n
  let projectTarget

  function mountHost() {
    wrapper = mount(PlatformHelpHost, {
      global: {
        provide: { platformHelp: help },
        stubs: { BaseButton: { template: '<button><slot /></button>' } },
      },
    })
  }

  function mountProjectTarget() {
    projectTarget = document.createElement('section')
    projectTarget.setAttribute('data-tour', 'project-summary')
    document.body.appendChild(projectTarget)
  }

  beforeEach(() => {
    originalUseRoute = globalThis.useRoute
    originalUseI18n = globalThis.useI18n
    route = reactive({ path: '/platform/projects/71/bugs' })
    global.useRoute = () => route
    global.useI18n = () => ({ t: (key) => key })
    auth = reactive({
      user: { user_id: 41 }, isClient: true, hasValidatedSession: true, needsProfileCompletion: false,
    })
    store = reactive({
      tours: [], tourEnabled: true, videoEnabled: false,
      fetchHelp: jest.fn().mockResolvedValue(true), reset: jest.fn(),
    })
    guidedTour = {
      activeTour: ref(null), completedTour: ref(null), isTourActive: ref(false),
      start: jest.fn().mockResolvedValue(true), pause: jest.fn().mockResolvedValue(undefined),
    }
    help = {
      tour: guidedTour, videoAvailable: ref(false), voiceVisible: ref(false), deliveryVisible: ref(false),
      activeSurface: ref(null), openVideo: jest.fn(),
    }
    usePlatformAuthStore.mockReturnValue(auth)
    usePlatformHelpStore.mockReturnValue(store)
    usePlatformGuidedTour.mockReturnValue(guidedTour)
    visibleTourTarget.mockReturnValue(undefined)
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    projectTarget?.remove()
    projectTarget = null
    restoreGlobal('useRoute', originalUseRoute)
    restoreGlobal('useI18n', originalUseI18n)
    jest.clearAllMocks()
  })

  it.each([
    ['the profile needs completion', { needsProfileCompletion: true }],
    ['the session has not been validated', { hasValidatedSession: false }],
  ])('does not start onboarding guidance while %s', async (_reason, status) => {
    // Fails if a guidance overlay obscures the required client profile-completion or session-validation flow.
    Object.assign(auth, status)
    store.tours = [generalTour]
    mountHost()
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledTimes(0)
    expect(store.fetchHelp).toHaveBeenCalledWith('71')
  })

  it('reinitializes help before refreshing after a session-user change', async () => {
    // Fails if a session replacement keeps the previous client’s active tour or catalog alive.
    mountHost()
    await flushPromises()
    guidedTour.pause.mockClear()
    store.reset.mockClear()
    store.fetchHelp.mockClear()
    guidedTour.start.mockClear()

    auth.user = { user_id: 42 }
    await flushPromises()

    expect(guidedTour.pause).toHaveBeenCalledTimes(1)
    expect(store.reset).toHaveBeenCalledTimes(1)
    expect(store.fetchHelp).toHaveBeenCalledWith('71')
    expect(guidedTour.pause.mock.invocationCallOrder[0]).toBeLessThan(store.reset.mock.invocationCallOrder[0])
    expect(store.reset.mock.invocationCallOrder[0]).toBeLessThan(store.fetchHelp.mock.invocationCallOrder[0])
    expect(guidedTour.start).toHaveBeenCalledTimes(0)
  })

  it.each([
    ['a visible voice recording control', true, 12],
    ['no voice recording control', false, 11],
  ])('selects the expected automatic guide with %s', async (_visibility, voiceVisible, expectedTourId) => {
    // Fails if voice help starts without its recording control or loses priority when the control is present.
    store.tours = [generalTour, voiceTour]
    visibleTourTarget.mockImplementation((key) => key === 'voice-report' && voiceVisible ? document.createElement('button') : undefined)
    mountHost()
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledWith(expectedTourId, { projectId: '71', manual: false })
  })

  it('starts with the guide of the deliveries where a case waits, and it is the only one of the visit', async () => {
    // Fails if the client reaches his first delivery and gets a general guide instead, or two guides in a row.
    store.tours = [generalTour, deliveryTour]
    let shown = ['delivery-progress', 'delivery-next']
    visibleTourTarget.mockImplementation((key) => shown.includes(key) ? document.createElement('button') : undefined)
    mountHost()
    await flushPromises()
    expect(guidedTour.start.mock.calls).toEqual([[14, { projectId: '71', manual: false }]])

    // He answers the only case that waited, and the button of the next one is gone.
    deliveryTour.status = 'completed'
    shown = ['delivery-progress']
    window.dispatchEvent(new Event('focus'))
    await flushPromises()
    deliveryTour.status = ''

    expect(guidedTour.start).toHaveBeenCalledTimes(1)
    expect(help.deliveryVisible.value).toBe(true)
  })

  it('invites to the video after a guide', async () => {
    // Fails if a finished guide no longer offers the video, on any page but the deliveries.
    store.videoEnabled = true
    help.videoAvailable.value = true
    guidedTour.completedTour.value = generalTour
    mountHost()
    await flushPromises()

    expect(wrapper.text()).toContain('platformHelp.videoInvitation')
  })

  it('on the deliveries the invitation waits until the client leaves the page', async () => {
    // Fails if the invitation covers the button of the next requirement, or if it is lost for having waited.
    let shown = ['delivery-progress']
    visibleTourTarget.mockImplementation((key) => shown.includes(key) ? document.createElement('button') : undefined)
    store.videoEnabled = true
    help.videoAvailable.value = true
    mountHost()
    await flushPromises()
    guidedTour.completedTour.value = deliveryTour
    await flushPromises()
    const [here, seen] = [wrapper.text(), []]
    for (const path of ['/platform/projects', '/platform/documents']) {
      shown = []
      route.path = path
      await flushPromises()
      seen.push(wrapper.text().includes('platformHelp.videoInvitation'))
    }

    expect(here).toBe('')
    expect(seen).toEqual([true, false])
  })

  it('keeps the first visit of the client when somebody of the team looks as him', async () => {
    // Fails if an impersonated session spends the guide that the client has not seen yet.
    auth.accessToken = tokenOf({ user_id: 41, impersonated_by: 9 })
    store.tours = [generalTour, deliveryTour]
    visibleTourTarget.mockReturnValue(document.createElement('button'))
    mountHost()
    await flushPromises()

    expect(guidedTour.start).not.toHaveBeenCalled()
    // Help still offers it to whoever wants to look at it.
    expect(help.deliveryVisible.value).toBe(true)
  })

  it.each([
    ['a validated session', 'hasValidatedSession', false, true],
    ['a completed profile', 'needsProfileCompletion', true, false],
  ])('starts the general guide after the same user gains %s', async (_transition, field, before, after) => {
    // Fails if a same-user eligibility transition never reconsiders the first-login guide.
    auth[field] = before
    store.tours = [generalTour]
    mountHost()
    await flushPromises()
    guidedTour.start.mockClear()

    auth[field] = after
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledWith(11, { projectId: '71', manual: false })
  })

  it('retries an automatic guide when its target mounts late', async () => {
    store.tours = [projectTour]
    visibleTourTarget.mockImplementation((key) => document.querySelector(`[data-tour="${key}"]`) || undefined)
    guidedTour.start.mockResolvedValueOnce(false).mockResolvedValueOnce(true)
    mountHost()
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledTimes(1)

    mountProjectTarget()
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledTimes(2)
    expect(guidedTour.start).toHaveBeenLastCalledWith(13, { projectId: '71', manual: false })
  })

  it('preserves a target-triggered retry while automatic startup is busy', async () => {
    const firstStart = deferred()
    store.tours = [projectTour]
    visibleTourTarget.mockImplementation((key) => document.querySelector(`[data-tour="${key}"]`) || undefined)
    guidedTour.start.mockImplementationOnce(() => firstStart.promise).mockResolvedValueOnce(true)
    mountHost()
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledTimes(1)

    mountProjectTarget()
    await flushPromises()
    expect(guidedTour.start).toHaveBeenCalledTimes(1)

    firstStart.resolve(false)
    await flushPromises()

    expect(guidedTour.start).toHaveBeenCalledTimes(2)
    expect(guidedTour.start).toHaveBeenLastCalledWith(13, { projectId: '71', manual: false })
  })
})
