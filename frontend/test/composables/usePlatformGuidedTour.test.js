import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { usePlatformGuidedTour } from '../../composables/usePlatformGuidedTour'
import { usePlatformHelpStore } from '../../stores/platform-help'
import { usePlatformSidebar } from '../../composables/usePlatformSidebar'
import { usePlatformHelpSurface } from '../../composables/usePlatformHelpSurface'
import { usePlatformTheme } from '../../composables/usePlatformTheme'

jest.mock('vue', () => {
  const actual = jest.requireActual('vue')
  return { ...actual, nextTick: (...args) => globalThis.__platformTourNextTick(...args) }
})
jest.mock('../../stores/platform-help', () => ({ usePlatformHelpStore: jest.fn() }))
jest.mock('../../composables/usePlatformSidebar', () => ({ usePlatformSidebar: jest.fn() }))
jest.mock('../../composables/usePlatformHelpSurface', () => ({ usePlatformHelpSurface: jest.fn() }))
jest.mock('../../composables/usePlatformTheme', () => ({ usePlatformTheme: jest.fn() }))
jest.mock('driver.js', () => ({ driver: (...args) => globalThis.__platformDriverFactory(...args) }))
const tourFixture = (steps) => ({
  id: 17,
  revision: 3,
  status: '',
  context: 'general',
  last_step: '',
  content: { title_es: 'Conoce la plataforma', steps },
})
const step = (target) => ({
  target,
  title_es: target === 'welcome' ? 'Bienvenida' : 'Proyectos',
  description_es: target === 'welcome' ? 'Te mostramos la plataforma.' : 'Encuentra tus proyectos aquí.',
})

function restoreGlobal(name, value) {
  if (value === undefined) delete globalThis[name]
  else globalThis[name] = value
}

function restoreWindowProperty(name, descriptor) {
  if (descriptor === undefined) delete window[name]
  else Object.defineProperty(window, name, descriptor)
}

describe('usePlatformGuidedTour', () => {
  let mounted = []
  let tour
  let store
  let sidebar
  let surface
  let driver
  let originalCSS
  let originalUseI18n
  let originalDriverFactory
  let originalNextTick
  let originalMatchMedia
  let originalScrollTo
  let originalScrollX
  let originalScrollY
  let originalResizeObserver
  let originalRequestAnimationFrame
  let originalCancelAnimationFrame

  function mountHarness() {
    const wrapper = mount(defineComponent({
      setup() {
        tour = usePlatformGuidedTour()
        return () => h('div')
      },
    }))
    mounted.push(wrapper)
  }

  function addTarget(key) {
    const target = document.createElement('button')
    target.setAttribute('data-tour', key)
    target.getClientRects = () => [{ width: 24, height: 24 }]
    target.scrollIntoView = jest.fn()
    document.body.appendChild(target)
    return target
  }

  beforeEach(() => {
    mounted = []
    document.body.innerHTML = ''
    originalCSS = globalThis.CSS
    originalUseI18n = globalThis.useI18n
    originalDriverFactory = globalThis.__platformDriverFactory
    originalNextTick = globalThis.__platformTourNextTick
    originalMatchMedia = Object.getOwnPropertyDescriptor(window, 'matchMedia')
    originalScrollTo = Object.getOwnPropertyDescriptor(window, 'scrollTo')
    originalScrollX = Object.getOwnPropertyDescriptor(window, 'scrollX')
    originalScrollY = Object.getOwnPropertyDescriptor(window, 'scrollY')
    originalResizeObserver = globalThis.ResizeObserver
    originalRequestAnimationFrame = Object.getOwnPropertyDescriptor(window, 'requestAnimationFrame')
    originalCancelAnimationFrame = Object.getOwnPropertyDescriptor(window, 'cancelAnimationFrame')
    global.CSS = { escape: (value) => value }
    globalThis.__platformTourNextTick = jest.fn().mockResolvedValue(undefined)
    global.useI18n = () => ({ t: (key) => key, locale: ref('es-CO') })
    window.matchMedia = jest.fn().mockReturnValue({ matches: false })
    window.scrollTo = jest.fn()
    Object.defineProperties(window, {
      scrollX: { configurable: true, value: 31 },
      scrollY: { configurable: true, value: 47 },
    })
    store = {
      fetchHelp: jest.fn().mockResolvedValue(true),
      acknowledge: jest.fn().mockResolvedValue(undefined),
      tourEnabled: true,
      tours: [tourFixture([step('welcome')])],
    }
    sidebar = { isMobileOpen: ref(false), isCollapsed: ref(true) }
    surface = {
      requestSurface: jest.fn(),
      releaseSurface: jest.fn(),
      registerSurface: jest.fn().mockReturnValue(jest.fn()),
      isTourActive: ref(false),
    }
    driver = { drive: jest.fn(), destroy: jest.fn(), getActiveIndex: jest.fn().mockReturnValue(0) }
    usePlatformHelpStore.mockReturnValue(store)
    usePlatformSidebar.mockReturnValue(sidebar)
    usePlatformHelpSurface.mockReturnValue(surface)
    usePlatformTheme.mockReturnValue({ isDark: ref(false) })
    globalThis.__platformDriverFactory = jest.fn().mockReturnValue(driver)
  })

  afterEach(() => {
    mounted.forEach((wrapper) => wrapper.unmount())
    document.body.innerHTML = ''
    restoreGlobal('CSS', originalCSS)
    restoreGlobal('useI18n', originalUseI18n)
    restoreGlobal('__platformDriverFactory', originalDriverFactory)
    restoreGlobal('__platformTourNextTick', originalNextTick)
    restoreWindowProperty('matchMedia', originalMatchMedia)
    restoreWindowProperty('scrollTo', originalScrollTo)
    restoreWindowProperty('scrollX', originalScrollX)
    restoreWindowProperty('scrollY', originalScrollY)
    restoreGlobal('ResizeObserver', originalResizeObserver)
    restoreWindowProperty('requestAnimationFrame', originalRequestAnimationFrame)
    restoreWindowProperty('cancelAnimationFrame', originalCancelAnimationFrame)
    jest.clearAllMocks()
  })

  it('starts a welcome-only tour after excluding a missing navigation target', async () => {
    // Fails if an unavailable navigation control is handed to Driver as a broken highlight.
    store.tours = [tourFixture([step('welcome'), step('documents')])]
    mountHarness()

    await expect(tour.start(17)).resolves.toBe(true)

    expect(globalThis.__platformDriverFactory).toHaveBeenCalledTimes(1)
    expect(globalThis.__platformDriverFactory.mock.calls[0][0].steps).toEqual([
      expect.objectContaining({ targetKey: 'welcome', element: undefined }),
    ])
    expect(driver.drive).toHaveBeenCalledWith(0)
  })

  it('restores the pre-tour mobile screen snapshot after closing', async () => {
    // Fails if closing a mobile navigation tour leaves the drawer, viewport, or keyboard focus displaced.
    const returnFocus = document.createElement('button')
    returnFocus.setAttribute('aria-label', 'Volver a la página')
    document.body.appendChild(returnFocus)
    returnFocus.focus()
    addTarget('projects')
    window.matchMedia = jest.fn().mockImplementation((query) => ({ matches: query === '(max-width: 767px)' }))
    store.tours = [tourFixture([step('projects')])]
    mountHarness()

    await tour.start(17)
    globalThis.__platformDriverFactory.mock.calls[0][0].onCloseClick()
    await flushPromises()

    expect(sidebar.isMobileOpen.value).toBe(false)
    expect(sidebar.isCollapsed.value).toBe(true)
    expect(window.scrollTo).toHaveBeenLastCalledWith(31, 47)
    expect(document.activeElement.getAttribute('aria-label')).toBe('Volver a la página')
    expect(store.acknowledge).toHaveBeenLastCalledWith(expect.objectContaining({ id: 17 }), 'skipped', 'projects', null, true)
  })

  it('exposes a project destination behind the mobile Help drawer', async () => {
    // Fails if opening a project guide leaves the global drawer covering Summary.
    addTarget('project-summary')
    window.matchMedia = jest.fn().mockImplementation((query) => ({ matches: query === '(max-width: 767px)' }))
    sidebar.isMobileOpen.value = true
    store.tours = [{ ...tourFixture([step('project-summary')]), context: 'project' }]
    mountHarness()

    await tour.start(17, { projectId: 71 })

    expect(sidebar.isMobileOpen.value).toBe(false)
    expect(tour.activeTour.value.id).toBe(17)
  })

  it('lets the page open what its steps point to before looking for them', async () => {
    // Fails if the steps about the data and the answer are dropped because the case was still closed.
    addTarget('delivery-progress')
    store.tours = [{ ...tourFixture([step('delivery-progress'), step('delivery-result')]), context: 'delivery' }]
    mountHarness()
    tour.prepareFor('delivery', async () => { addTarget('delivery-result') })

    await tour.start(17, { projectId: 71 })

    expect(globalThis.__platformDriverFactory.mock.calls[0][0].steps.map((item) => item.targetKey)).toEqual(['delivery-progress', 'delivery-result'])
  })

  it('forgets how to prepare a page that was left, and keeps the one of the page that followed', async () => {
    // Fails if leaving a page removes the preparation of the next one, or opens something that is no longer there.
    addTarget('delivery-progress')
    store.tours = [{ ...tourFixture([step('delivery-progress')]), context: 'delivery' }]
    mountHarness()
    const [before, after] = [jest.fn(), jest.fn()]
    const forgetBefore = tour.prepareFor('delivery', before)
    const forgetAfter = tour.prepareFor('delivery', after)
    forgetBefore()
    await tour.start(17, { projectId: 71 })
    forgetAfter()
    await tour.start(17, { projectId: 71 })

    expect(before).not.toHaveBeenCalled()
    expect(after).toHaveBeenCalledTimes(1)
  })

  it('keeps the visible menu destination across repeated breakpoint measurements', async () => {
    // Driver returns a resolved active-step copy but re-reads configured steps on drive().
    const desktopTarget = addTarget('projects')
    const mobileTarget = addTarget('projects')
    mobileTarget.getClientRects = () => []
    const frames = []
    window.requestAnimationFrame = jest.fn((callback) => { frames.push(callback); return frames.length })
    window.cancelAnimationFrame = jest.fn()
    driver.refresh = jest.fn()
    driver.getActiveElement = jest.fn().mockReturnValue(desktopTarget)
    store.tours = [tourFixture([step('projects')])]
    mountHarness()
    await tour.start(17)
    const config = globalThis.__platformDriverFactory.mock.calls[0][0]
    driver.getConfig = jest.fn().mockReturnValue(config)
    driver.getActiveStep = jest.fn().mockReturnValue({ ...config.steps[0] })
    desktopTarget.getClientRects = () => []
    mobileTarget.getClientRects = () => [{ width: 24, height: 24 }]
    window.matchMedia = jest.fn().mockImplementation((query) => ({ matches: query === '(max-width: 767px)' }))

    window.dispatchEvent(new Event('resize'))
    await frames.shift()()
    window.dispatchEvent(new Event('resize'))
    await frames.shift()()

    expect(config.steps[0].element).toBe(mobileTarget)
    expect(driver.drive).toHaveBeenCalledTimes(2)
    expect(driver.refresh).toHaveBeenCalledTimes(1)
  })

  it('releases pending layout work when the guide closes', async () => {
    // Fails if a closed guide keeps a DOM observer or queued measurement alive.
    const observed = new Set()
    const frames = new Map()
    globalThis.ResizeObserver = jest.fn(() => ({
      observe: (element) => observed.add(element),
      unobserve: (element) => observed.delete(element),
      disconnect: () => observed.clear(),
    }))
    window.requestAnimationFrame = jest.fn((callback) => { frames.set(1, callback); return 1 })
    window.cancelAnimationFrame = jest.fn((frame) => frames.delete(frame))
    const target = addTarget('projects')
    store.tours = [tourFixture([step('projects')])]
    mountHarness()
    await tour.start(17)
    expect(observed.has(target)).toBe(true)
    window.dispatchEvent(new Event('resize'))
    expect(frames.size).toBe(1)

    await tour.cancel()

    expect(observed.size).toBe(0)
    expect(frames.size).toBe(0)
  })

  it('cancels a run paused while a navigation target is being prepared', async () => {
    // Fails if a route change during target preparation opens Driver after the user has already left the tour.
    let releaseTargetPreparation
    let targetPreparationReached
    const targetPreparation = new Promise((resolve) => { releaseTargetPreparation = resolve })
    const targetPreparationReachedPromise = new Promise((resolve) => { targetPreparationReached = resolve })
    globalThis.__platformTourNextTick.mockImplementationOnce(() => {
      targetPreparationReached()
      return targetPreparation
    })
    window.matchMedia = jest.fn().mockImplementation((query) => ({ matches: query === '(max-width: 767px)' }))
    store.tours = [tourFixture([step('projects')])]
    mountHarness()

    const starting = tour.start(17)
    await targetPreparationReachedPromise
    await tour.pause()
    releaseTargetPreparation()

    await expect(starting).resolves.toBe(false)
    expect(globalThis.__platformDriverFactory).toHaveBeenCalledTimes(0)
    expect(sidebar.isMobileOpen.value).toBe(false)
  })

  it('does not open Driver when a start is paused in the same turn', async () => {
    // Fails if start captures its cancellation token after a same-turn pause and opens a stale guide.
    mountHarness()

    const starting = tour.start(17)
    await tour.pause()

    await expect(starting).resolves.toBe(false)
    expect(globalThis.__platformDriverFactory).toHaveBeenCalledTimes(0)
    expect(store.fetchHelp).toHaveBeenCalledTimes(0)
  })

  it('does not drive a next step after the active tour is paused', async () => {
    // Fails if a delayed catalog refresh advances a Driver instance after its tour was paused.
    let releaseRefresh
    let refreshRequested
    const refresh = new Promise((resolve) => { releaseRefresh = resolve })
    const refreshRequestedPromise = new Promise((resolve) => { refreshRequested = resolve })
    addTarget('projects')
    store.tours = [tourFixture([step('welcome'), step('projects')])]
    mountHarness()
    await tour.start(17)
    store.fetchHelp.mockImplementationOnce(() => {
      refreshRequested()
      return refresh
    })

    globalThis.__platformDriverFactory.mock.calls[0][0].onNextClick()
    await refreshRequestedPromise
    await tour.pause()
    releaseRefresh(true)
    await flushPromises()

    expect(driver.drive).toHaveBeenCalledTimes(1)
    expect(store.acknowledge).toHaveBeenLastCalledWith(expect.objectContaining({ id: 17 }), 'paused', 'welcome', null, true)
  })

  describe('with the real card on the page', () => {
    // The first event of a touch, as the browser gives it: whoever cancels it leaves some versions of Safari without a click.
    const touch = (element) => {
      const event = new Event('pointerdown', { bubbles: true, cancelable: true })
      element.dispatchEvent(event)
      return event
    }
    const card = (part) => document.querySelector(`[data-testid="platform-tour-${part}"]`)
    const around = () => document.querySelector('.driver-overlay path')

    beforeEach(async () => {
      globalThis.__platformDriverFactory = jest.requireActual('driver.js').driver
      store.tours = [tourFixture(['Uno', 'Dos', 'Tres'].map((title) => ({ ...step('welcome'), title_es: title })))]
      window.matchMedia = jest.fn().mockReturnValue({ matches: true })
      mountHarness()
      await tour.start(17)
      // Driver draws what surrounds the card in the next frame.
      await new Promise((resolve) => window.requestAnimationFrame(resolve))
    })

    it.each([['the button to go on', () => card('next')], ['the button to leave', () => card('skip')], ['the page around it', around]])(
      'never cancels the first event of a touch on %s', async (_name, where) => {
        // Fails if a touch that lands on the guide is cancelled before the browser turns it into a click.
        expect(touch(where()).defaultPrevented).toBe(false)
      })

    it.each([
      ['a touch around the card', () => around().dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))],
      ['Escape', () => window.dispatchEvent(new KeyboardEvent('keyup', { key: 'Escape' }))],
    ])('leaves it with %s, like the button that skips', async (_name, leave) => {
      // Fails if somebody can stay inside a guide that opened by itself.
      leave()
      await flushPromises()

      expect(card('popover')).toBeNull()
      expect(store.acknowledge).toHaveBeenLastCalledWith(expect.objectContaining({ id: 17 }), 'skipped', 'welcome', null, true)
    })

    it('goes on one step for a quick double press', async () => {
      // Fails if the second press, answered before the first one, skips a step that nobody read.
      let answer
      store.fetchHelp.mockReturnValueOnce(new Promise((resolve) => { answer = resolve }))
      card('next').click()
      card('next').click()
      await flushPromises()
      answer(true)
      await flushPromises()

      expect(card('popover').textContent).toContain('Dos')
    })

    it.each([['around the card', around], ['on the button that leaves', () => card('skip')]])(
      'a touch %s right after going on was meant for the card that moved', async (_name, where) => {
        // Fails if the second half of a double touch closes the guide, or if nothing closes it afterwards.
        const press = async () => { where().dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); await flushPromises(); return card('popover') !== null }
        const now = jest.spyOn(performance, 'now').mockReturnValue(1000)
        card('next').click()
        await flushPromises()
        const atOnce = await press()
        now.mockReturnValue(1600)
        const later = await press()
        now.mockRestore()

        expect([atOnce, later]).toEqual([true, false])
      })

    it('lets somebody leave while the next step takes long to come', async () => {
      // Fails if a slow connection keeps the client inside the guide until the server answers.
      const now = jest.spyOn(performance, 'now').mockReturnValue(1000)
      store.fetchHelp.mockReturnValue(new Promise(() => {}))
      card('next').click()
      now.mockReturnValue(1600)
      card('skip').click()
      await flushPromises()
      now.mockRestore()

      expect(card('popover')).toBeNull()
      expect(store.acknowledge).toHaveBeenLastCalledWith(expect.objectContaining({ id: 17 }), 'skipped', 'welcome', null, true)
    })

    it('lets go of the touches of the page once it closes', async () => {
      // Fails if the guide keeps listening to the page after it left.
      const seen = jest.fn()
      const leftover = document.createElement('div')
      leftover.className = 'platform-guided-tour'
      document.body.append(leftover)
      document.addEventListener('pointerdown', seen)
      touch(leftover)
      await tour.cancel()
      touch(leftover)
      document.removeEventListener('pointerdown', seen)

      expect(seen).toHaveBeenCalledTimes(1)
    })
  })

  it('acknowledges welcome when cancellation precedes Driver highlighting', async () => {
    mountHarness()

    await tour.start(17)
    await tour.cancel()

    expect(store.acknowledge).toHaveBeenLastCalledWith(expect.objectContaining({ id: 17 }), 'skipped', 'welcome', null, true)
  })

  it('acknowledges the final destination when completion precedes Driver highlighting', async () => {
    addTarget('projects')
    store.tours = [tourFixture([step('welcome'), step('projects')])]
    mountHarness()

    await tour.start(17)
    const options = globalThis.__platformDriverFactory.mock.calls[0][0]
    options.onNextClick()
    await flushPromises()
    options.onDoneClick()
    await flushPromises()

    expect(driver.drive).toHaveBeenLastCalledWith(1)
    expect(store.acknowledge).toHaveBeenLastCalledWith(expect.objectContaining({ id: 17 }), 'completed', 'projects', null, true)
  })
})
