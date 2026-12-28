<template>
  <div v-if="sessionUnchecked || noticeHeld" class="flex min-h-screen items-center justify-center bg-surface-muted px-4 py-12 text-text-default">
    <PlatformAccessNotice :checking="checking" @retry="checkAgain" @logout="handleLogout" />
  </div>
  <div
    v-else
    :class="[
      hasCover ? 'platform-cover' : '',
      hasCover && isCoverDark ? 'platform-cover-dark' : '',
      hasTheme && !hasCover ? 'platform-color-only' : '',
    ]"
    class="relative min-h-screen text-text-default"
  >
    <!-- Background: cover image fixed behind everything -->
    <div
      v-if="hasCover"
      data-testid="platform-cover"
      class="fixed inset-0 z-0 bg-cover bg-center bg-no-repeat"
      :style="coverBgStyle"
    />
    <!-- Default solid background when no cover -->
    <div v-if="!hasCover && !hasTheme" class="fixed inset-0 z-0 bg-surface-muted" />

    <!-- Desktop sidebar (hidden on mobile) -->
    <div class="hidden md:block">
      <PlatformSidebar
        :is-collapsed="isCollapsed"
        :is-dark="isDark"
        @logout="handleLogout"
      />
    </div>

    <!-- Mobile top bar -->
    <div
      class="mobile-topbar sticky top-0 z-30 flex h-14 items-center justify-between border-b border-input-border/[0.06] px-4 md:hidden"
      data-hosting-offset="top"
      :class="hasCover ? '' : 'bg-surface/80 backdrop-blur-xl dark:bg-surface-muted/90'"
    >
      <BaseButton
        unstyled
        icon-only
        type="button"
        aria-label="Abrir navegación"
        class="flex h-10 w-10 items-center justify-center rounded-full bg-primary-soft text-text-brand dark:bg-surface dark:text-white"
        @click="openMobile"
      >
        <svg class="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16" />
        </svg>
      </BaseButton>
      <NuxtLink :to="localePath('/platform/projects')" class="text-base font-bold tracking-tight text-text-brand dark:text-white">
        Project<span class="text-text-muted dark:text-text-brand">App.</span>
      </NuxtLink>
      <div class="h-8 w-8 shrink-0 overflow-hidden rounded-full">
        <img v-if="authStore.user?.avatar_display_url" :src="authStore.user.avatar_display_url" alt="Avatar" class="h-full w-full object-cover" />
        <div v-else class="flex h-full w-full items-center justify-center bg-profile-avatar text-xs font-bold text-on-profile-avatar">
          {{ authStore.userInitials }}
        </div>
      </div>
    </div>

    <!-- Mobile drawer -->
    <PlatformMobileDrawer
      :is-open="isMobileOpen"
      :is-dark="isDark"
      @close="closeMobile"
      @logout="handleLogout"
      @toggle-theme="toggle"
      @open-theme-picker="showThemePicker = true"
    />

    <!-- Main content -->
    <main
      :class="[
        'relative z-10 transition-all duration-300 ease-in-out',
        'px-4 py-6 sm:px-6 lg:px-8',
        isCollapsed ? 'md:ml-[64px]' : 'md:ml-[240px]',
      ]"
    >
      <div class="mx-auto max-w-screen-2xl">
        <slot v-if="featureStore.routeAllowed(currentRoute.path)" />
        <PlatformAccessNotice v-else-if="featureStore.error" :checking="checking" @retry="checkAgain" @logout="handleLogout" />
      </div>
    </main>

    <ClientOnly><AppiWidget /></ClientOnly>
    <PlatformHelpHost />
    <PlatformHelpVideoModal v-if="authStore.isClient" />

    <!-- Theme picker popover -->
    <Teleport to="body">
      <Transition name="theme-popover">
        <div
          v-if="showThemePicker"
          role="dialog"
          aria-modal="true"
          aria-labelledby="platform-theme-title"
          class="fixed inset-0 z-50 flex items-end justify-center bg-black/30 px-4 pb-4 backdrop-blur-sm sm:items-center sm:pb-0"
          @click.self="showThemePicker = false"
        >
          <div class="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-3xl border border-input-border/[0.06] bg-surface p-6 shadow-2xl dark:border-white/[0.06] sm:p-8">
            <div class="mb-5 flex items-center justify-between">
              <div>
                <h3 id="platform-theme-title" class="text-lg font-semibold text-text-brand dark:text-white">Personalizar interfaz</h3>
                <p class="mt-1 text-xs text-text-muted">Escoge un color y una imagen para hacer tuyo este espacio.</p>
              </div>
              <BaseButton
                unstyled
                icon-only
                type="button"
                aria-label="Cerrar personalización"
                class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-text-muted transition hover:bg-primary-soft hover:text-text-brand dark:hover:bg-surface/[0.06] dark:hover:text-white"
                @click="showThemePicker = false"
              >
                <svg class="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" /></svg>
              </BaseButton>
            </div>
            <ThemePicker />
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup>
import { usePlatformFeaturesStore } from '~/stores/platform-features'
import { provide, watch, onMounted, onBeforeUnmount, ref, computed } from 'vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformTheme } from '~/composables/usePlatformTheme'
import { usePlatformSidebar } from '~/composables/usePlatformSidebar'
import { usePlatformCustomTheme } from '~/composables/usePlatformCustomTheme'
import PlatformSidebar from '~/components/platform/PlatformSidebar.vue'
import AppiWidget from '~/components/platform/AppiWidget.vue'
import PlatformMobileDrawer from '~/components/platform/PlatformMobileDrawer.vue'
import ThemePicker from '~/components/platform/ThemePicker.vue'
import '~/assets/styles/platform-guided-tour.css'
import PlatformAccessNotice from '~/components/platform/PlatformAccessNotice.vue'
import PlatformHelpHost from '~/components/platform/PlatformHelpHost.vue'
import PlatformHelpVideoModal from '~/components/platform/PlatformHelpVideoModal.vue'
import { usePlatformHelp } from '~/composables/usePlatformHelp'

const featureStore = usePlatformFeaturesStore()
const route = useRoute()
// `route` waits for the page to be drawn, and with the notice in its place it is not: this one is the address.
const { currentRoute } = useRouter()
const localePath = useLocalePath()
const authStore = usePlatformAuthStore()
const { isDark, toggle, hydrate: hydrateTheme } = usePlatformTheme()
const {
  isCollapsed,
  isMobileOpen,
  hydrate: hydrateSidebar,
  toggle: toggleSidebar,
  openMobile,
  closeMobile,
  setupResizeListener,
  cleanupResizeListener,
} = usePlatformSidebar()

const {
  themeColor,
  coverImage,
  customCoverImageUrl,
  hasTheme,
  hasCover,
  isCoverDark,
  hydrate: hydrateCustomTheme,
  release: releaseCustomTheme,
  applyTheme: applyCustomTheme,
} = usePlatformCustomTheme()

const platformHelp = usePlatformHelp()
provide('platformHelp', platformHelp)

const showThemePicker = ref(false)

const coverBgStyle = computed(() => {
  const url = customCoverImageUrl.value || (coverImage.value ? `/static/cover_gallery/${coverImage.value}` : '')
  return url ? { backgroundImage: `url(${encodeURI(url)})` } : {}
})

authStore.hydrate()

/** The server has not said yet whose session this is, so nothing is drawn with what the browser keeps of it. */
const sessionUnchecked = computed(() => Boolean(authStore.accessToken) && !authStore.hasValidatedSession)
const checking = ref(false)
/** The menu and the page cannot appear halfway: neither before the guard decides, nor while the person signs out. */
const noticeHeld = ref(false)

/** Goes through the guard again, because the role and what is available also have to be checked. */
async function checkAgain() {
  const { path, query, hash } = currentRoute.value
  checking.value = true
  noticeHeld.value = sessionUnchecked.value
  try {
    await navigateTo({ path, query, hash, force: true }, { replace: true })
  } finally {
    checking.value = false
    noticeHeld.value = false
  }
}

watch(sessionUnchecked, (unchecked) => { if (!unchecked) hydrateCustomTheme() })

onMounted(() => {
  hydrateTheme()
  applyDocumentTheme()
  hydrateSidebar()
  if (!sessionUnchecked.value) hydrateCustomTheme()
  setupResizeListener()
  window.addEventListener('focus', refreshFeatures)
})

onBeforeUnmount(() => {
  window.removeEventListener('focus', refreshFeatures)
  cleanupResizeListener()
  releaseCustomTheme()
  document.documentElement.classList.remove('dark')
})

// Portals render under body, so the document must own the active mode.
// The incoming layout applies its own independently persisted preference.
function applyDocumentTheme() {
  if (typeof document === 'undefined') return
  document.documentElement.classList.toggle('dark', isDark.value)
}

watch(isDark, () => {
  applyDocumentTheme()
  applyCustomTheme()
}, { flush: 'sync' })

provide('toggleSidebar', toggleSidebar)
provide('toggleTheme', toggle)
provide('showThemePicker', showThemePicker)

watch(() => route.fullPath, () => {
  closeMobile()
})

async function refreshFeatures() {
  const actorId = authStore.user?.user_id
  if (!authStore.isClient || sessionUnchecked.value) return
  // Without an answer the page stays as it is, with what the person was writing: the server decides again in every call.
  if (!await featureStore.refresh()) return
  const [{ usePlatformAIStore }, { usePlatformChatbotStore }, { usePlatformHelpStore }] = await Promise.all([
    import('~/stores/platform-ai'), import('~/stores/platform-chatbot'), import('~/stores/platform-help'),
  ])
  if (actorId !== authStore.user?.user_id) return
  await Promise.all([usePlatformAIStore().refreshCapabilities(), usePlatformChatbotStore().refreshCapabilities(), usePlatformHelpStore().fetchHelp(route.params.id)])
  if (actorId !== authStore.user?.user_id) return
  if (!featureStore.routeAllowed(currentRoute.value.path)) await navigateTo(localePath('/platform/unavailable'))
}

watch(() => authStore.user?.user_id, async (id) => {
  featureStore.reset()
  const [{ usePlatformAIStore }, { usePlatformChatbotStore }, { usePlatformHelpStore }] = await Promise.all([
    import('~/stores/platform-ai'), import('~/stores/platform-chatbot'), import('~/stores/platform-help'),
  ])
  if (id !== authStore.user?.user_id) return
  usePlatformAIStore().reset()
  usePlatformChatbotStore().bindActor(id)
  usePlatformHelpStore().reset()
  refreshFeatures()
})

// A full page load: the next session starts with every store empty.
async function handleLogout() {
  noticeHeld.value = sessionUnchecked.value
  authStore.logout()
  await navigateTo(localePath('/platform/login'), { external: true })
}

const _platformRouteMap = [
  { path: localePath('/platform/collection-accounts'), label: 'Cuentas cobro' },
  { path: localePath('/platform/complete-profile'), label: 'Completar perfil' },
  { path: localePath('/platform/notifications'), label: 'Notificaciones' },
  { path: localePath('/platform/deliverables'), label: 'Recursos' },
  { path: localePath('/platform/dashboard'), label: 'Dashboard' },
  { path: localePath('/platform/payments'), label: 'Hosting' },
  { path: localePath('/platform/projects'), label: 'Proyectos' },
  { path: localePath('/platform/clients'), label: 'Clientes' },
  { path: localePath('/platform/changes'), label: 'Cambios' },
  { path: localePath('/platform/profile'), label: 'Perfil' },
  { path: localePath('/platform/board'), label: 'Tablero' },
  { path: localePath('/platform/bugs'), label: 'Bugs' },
]

const _platformDynamic = [
  { re: /\/platform\/projects\/[^/]+\/collection-accounts/, label: 'Cuentas cobro' },
  { re: /\/platform\/projects\/[^/]+\/data-model/, label: 'Modelo datos' },
  { re: /\/platform\/projects\/[^/]+\/deliverables\/[^/]+/, label: 'Recurso' },
  { re: /\/platform\/projects\/[^/]+\/deliverables/, label: 'Recursos' },
  { re: /\/platform\/projects\/[^/]+\/payments/, label: 'Hosting' },
  { re: /\/platform\/projects\/[^/]+\/changes/, label: 'Cambios' },
  { re: /\/platform\/projects\/[^/]+\/board/, label: 'Tablero' },
  { re: /\/platform\/projects\/[^/]+\/bugs/, label: 'Bugs' },
  { re: /\/platform\/projects\/[^/]+/, label: 'Proyecto' },
  { re: /\/platform\/collection-accounts\/[^/]+/, label: 'Cuenta cobro' },
  { re: /\/platform\/clients\/[^/]+/, label: 'Cliente' },
]

const _platformViewLabel = computed(() => {
  const p = route.path
  for (const { re, label } of _platformDynamic) {
    if (re.test(p)) return label
  }
  for (const { path, label, exact } of _platformRouteMap) {
    if (exact ? p === path : p === path || p.startsWith(path + '/')) return label
  }
  return null
})

useHead(() => ({
  title: _platformViewLabel.value ? `Project App (${_platformViewLabel.value})` : 'Project App',
}))
</script>

<style scoped>
.theme-popover-enter-active,
.theme-popover-leave-active {
  transition: opacity 0.25s ease;
}
.theme-popover-enter-from,
.theme-popover-leave-to {
  opacity: 0;
}
</style>
