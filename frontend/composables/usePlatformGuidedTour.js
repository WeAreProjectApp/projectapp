import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { usePlatformHelpStore } from '~/stores/platform-help'
import { usePlatformSidebar } from '~/composables/usePlatformSidebar'
import { usePlatformHelpSurface } from '~/composables/usePlatformHelpSurface'
import { usePlatformTheme } from '~/composables/usePlatformTheme'

export function visibleTourTarget(key) {
  return [...document.querySelectorAll(`[data-tour="${CSS.escape(key)}"]`)]
    .find((element) => element.getClientRects().length && getComputedStyle(element).visibility !== 'hidden')
}

/**
 * Driver cancels the first event of a touch on its card and around it, and some versions of Safari then never send the
 * click that it waits for: nobody could go on or leave. It does not need that event, so it never gets to see it.
 */
function keepTheTouch(event) {
  if (event.target.closest?.('.platform-guided-tour, .driver-overlay')) event.stopImmediatePropagation()
}

/** How long a quick second touch can come after the first one, or land where the card was before it moved. */
const SECOND_TOUCH = 500

/** Driver is client-only and loaded on demand. Copy always enters through textContent. */
export function usePlatformGuidedTour() {
  const store = usePlatformHelpStore()
  const sidebar = usePlatformSidebar()
  const surface = usePlatformHelpSurface()
  const { isDark } = usePlatformTheme()
  const { t, locale } = useI18n()
  const activeTour = ref(null)
  const completedTour = ref(null)
  const currentStep = ref('')
  let driver = null
  let snapshot = null
  let ending = false
  let manualRun = false
  let moving = false
  let lastMove = -Infinity
  let runProject = null
  let runToken = 0
  let unregister = null
  let layoutObserver = null
  let layoutFrame = null
  let observedTarget = null

  const preparations = new Map()

  const language = computed(() => locale.value.startsWith('en') ? 'en' : 'es')

  /** What a page has to open before the steps of its tour are looked for. It returns how to forget it. */
  function prepareFor(context, prepare) {
    preparations.set(context, prepare)
    return () => { if (preparations.get(context) === prepare) preparations.delete(context) }
  }

  /** Just after a touch on «Siguiente», while the card moves and just after it, another touch was not meant to leave. */
  const strayTouch = () => performance.now() - lastMove < SECOND_TOUCH

  function restore() {
    if (!snapshot) return
    sidebar.isMobileOpen.value = snapshot.mobile
    sidebar.isCollapsed.value = snapshot.collapsed
    window.scrollTo(snapshot.scrollX, snapshot.scrollY)
    snapshot.focus?.focus?.({ preventScroll: true })
    snapshot = null
  }

  async function finish(status) {
    if (ending || !activeTour.value) return
    ending = true
    runToken += 1
    const tour = activeTour.value
    const step = currentStep.value
    if (status === 'completed') completedTour.value = tour
    activeTour.value = null
    stopTrackingLayout()
    window.removeEventListener('pointerdown', keepTheTouch, true)
    driver?.destroy()
    driver = null
    surface.releaseSurface('tour')
    unregister?.()
    unregister = null
    restore()
    ending = false
    await store.acknowledge(tour, status, step, runProject, manualRun)
  }

  function pause() {
    runToken += 1
    if (!activeTour.value) restore()
    return finish('paused')
  }

  async function prepareTarget(key) {
    const globalNav = ['projects', 'documents', 'collection-accounts', 'hosting', 'notifications', 'profile', 'help'].includes(key)
    const mobile = window.matchMedia('(max-width: 767px)').matches
    // A project/form destination must be exposed, even when Help opened in the drawer.
    sidebar.isMobileOpen.value = globalNav && mobile
    if (globalNav && !mobile) sidebar.isCollapsed.value = false
    await nextTick()
    const target = visibleTourTarget(key)
    target?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' })
    return target
  }

  function observeTarget(element) {
    if (observedTarget === element) return
    if (observedTarget) layoutObserver?.unobserve(observedTarget)
    observedTarget = element
    if (element) layoutObserver?.observe(element)
  }

  function refreshLayout() {
    if (!driver || !activeTour.value || layoutFrame !== null) return
    const token = runToken
    layoutFrame = window.requestAnimationFrame(async () => {
      layoutFrame = null
      if (!driver || !activeTour.value || token !== runToken) return
      const instance = driver
      const key = currentStep.value
      const element = await prepareTarget(key)
      if (driver !== instance || token !== runToken || currentStep.value !== key) return
      if (!element && key !== 'welcome') { await pause(); return }
      observeTarget(element)
      const index = instance.getActiveIndex()
      const step = instance.getConfig().steps?.[index]
      if (element && step && step.element !== element) {
        // Driver resolves an active-step copy; drive() reads the configured step.
        step.element = element
        instance.drive(index)
      } else instance.refresh()
    })
  }

  function stopTrackingLayout() {
    window.removeEventListener('resize', refreshLayout)
    document.removeEventListener('transitionend', refreshLayout)
    layoutObserver?.disconnect()
    layoutObserver = null
    observedTarget = null
    if (layoutFrame !== null) window.cancelAnimationFrame(layoutFrame)
    layoutFrame = null
  }

  function trackLayout(element) {
    if (typeof ResizeObserver !== 'undefined') {
      layoutObserver = new ResizeObserver(refreshLayout)
      const content = document.querySelector('main')
      if (content) layoutObserver.observe(content)
    }
    observeTarget(element)
    window.addEventListener('resize', refreshLayout)
    document.addEventListener('transitionend', refreshLayout)
  }

  async function start(tourId, { projectId = null, manual = true } = {}) {
    completedTour.value = null
    const previous = pause()
    const token = ++runToken
    await previous
    if (token !== runToken) return false
    if (!await store.fetchHelp(projectId) || !store.tourEnabled || token !== runToken) return false
    const tour = store.tours.find((item) => item.id === tourId)
    if (!tour || (!manual && ['completed', 'skipped', 'paused'].includes(tour.status))) return false
    const { driver: createDriver } = await import('driver.js')
    await import('driver.js/dist/driver.css')
    if (token !== runToken) return false
    snapshot = { mobile: sidebar.isMobileOpen.value, collapsed: sidebar.isCollapsed.value,
      focus: document.activeElement, scrollX: window.scrollX, scrollY: window.scrollY }
    manualRun = manual
    runProject = projectId
    moving = false
    lastMove = -Infinity
    await preparations.get(tour.context)?.()
    if (token !== runToken) return false
    // Global navigation is opened before measuring, while project tabs already exist.
    const steps = []
    for (const step of tour.content.steps) {
      const element = step.target === 'welcome' ? null : await prepareTarget(step.target)
      if (token !== runToken) return false
      if (!element && step.target !== 'welcome') continue
      const title = document.createElement('span')
      title.textContent = step[`title_${language.value}`]
      const description = document.createElement('p')
      description.textContent = step[`description_${language.value}`]
      steps.push({ element: element || undefined, targetKey: step.target,
        disableActiveInteraction: step.target !== 'platform-appi-launcher',
        popover: { title: title.outerHTML, description: description.outerHTML } })
    }
    if (!steps.length) { restore(); return false }
    activeTour.value = tour
    surface.requestSurface('tour')
    unregister = surface.registerSurface('tour', () => { void pause() })

    async function advance(direction) {
      const currentId = activeTour.value?.id
      if (!currentId || moving) return
      moving = true
      lastMove = performance.now()
      const loaded = await store.fetchHelp(projectId)
      if (token !== runToken || !driver) return
      if (!loaded || !store.tourEnabled || !store.tours.some((item) => item.id === currentId)) { await pause(); return }
      const available = new Set(store.tours.find((item) => item.id === currentId).content.steps.map((step) => step.target))
      let index = driver.getActiveIndex() + direction
      while (index >= 0 && index < steps.length) {
        const key = steps[index].targetKey
        const element = await prepareTarget(key)
        if (token !== runToken || !driver) return
        if (available.has(key) && (key === 'welcome' || element)) {
          steps[index].element = element || undefined
          currentStep.value = key
          observeTarget(element)
          lastMove = performance.now()
          driver.drive(index)
          return
        }
        index += direction
      }
      moving = false
      if (direction > 0) await finish('completed')
    }

    window.addEventListener('pointerdown', keepTheTouch, true)
    driver = createDriver({
      animate: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
      // It opens by itself, so there is always a way out: Escape and a touch around the card leave it, like «Saltar».
      showProgress: true, allowClose: true, overlayClickBehavior: () => { if (!strayTouch()) void finish('skipped') },
      disableActiveInteraction: true, popoverClass: 'platform-guided-tour',
      nextBtnText: t('platformHelp.next'), prevBtnText: t('platformHelp.previous'),
      doneBtnText: t('platformHelp.done'), progressText: t('platformHelp.progress', { current: '{{current}}', total: '{{total}}' }),
      steps, onDoneClick: () => { void finish('completed') }, onNextClick: () => { void advance(1) }, onPrevClick: () => { void advance(-1) },
      onCloseClick: () => { if (!strayTouch()) void finish('skipped') },
      onDestroyStarted: () => { if (!ending) void finish('skipped') },
      onHighlighted: (_element, step) => {
        if (token !== runToken || !activeTour.value) return
        // Refresh next frame, after Driver commits its settled element internally.
        refreshLayout()
        void store.acknowledge(tour, 'in_progress', step.targetKey, projectId, manual)
      },
      onPopoverRender: ({ wrapper, closeButton, nextButton, previousButton }) => {
        if (moving) { moving = false; lastMove = performance.now() }
        wrapper.setAttribute('data-testid', 'platform-tour-popover')
        wrapper.setAttribute('role', 'dialog')
        wrapper.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
        wrapper.setAttribute('aria-label', tour.content[`title_${language.value}`])
        nextButton.setAttribute('data-testid', 'platform-tour-next')
        previousButton.setAttribute('data-testid', 'platform-tour-previous')
        closeButton.setAttribute('data-testid', 'platform-tour-skip')
        closeButton.textContent = t('platformHelp.skip')
        closeButton.setAttribute('aria-label', t('platformHelp.skip'))
        // Leaving comes last, for the eyes and for the keyboard. Driver gives the focus to the first button, right after this.
        wrapper.append(closeButton)
        window.requestAnimationFrame(() => nextButton.focus({ preventScroll: true }))
      },
    })
    const resumeIndex = ['paused', 'in_progress'].includes(tour.status) ? steps.findIndex((step) => step.targetKey === tour.last_step) : 0
    const index = Math.max(0, resumeIndex)
    const element = await prepareTarget(steps[index].targetKey)
    if (token !== runToken || !driver) return false
    steps[index].element = element || undefined
    currentStep.value = steps[index].targetKey
    driver.drive(index)
    trackLayout(element)
    return true
  }

  function cancel() { return finish('skipped') }
  onBeforeUnmount(() => { void pause(); runToken += 1 })
  return { start, pause, cancel, prepareFor, activeTour, completedTour, isTourActive: surface.isTourActive }
}
