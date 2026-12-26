<script setup>
import { computed } from 'vue'
import ProjectShell from '~/components/platform/projects/ProjectShell.vue'
import ProjectRequirements from '~/components/platform/requirements/ProjectRequirements.vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformFeaturesStore } from '~/stores/platform-features'
import { usePlatformApi } from '~/composables/usePlatformApi'
import { createPlatformOutlineApi } from '~/services/requirementOutlineApi'
import { hasPersonalPlatformSession } from '~/services/projectCollaborationSession'

// With a case in the address, the case decides where the page is, also on the way back.
definePageMeta({ middleware: ['platform-auth'], layout: 'platform', scrollToTop: to => !to.query.caso })
const route = useRoute()
const router = useRouter()
const localePath = useLocalePath()
const auth = usePlatformAuthStore()
const features = usePlatformFeaturesStore()
const { t } = useI18n()
const projectId = computed(() => Number(route.params.id))
const transport = usePlatformApi()
const api = computed(() => createPlatformOutlineApi(transport, projectId.value))
const personal = computed(() => auth.isAuthenticated && hasPersonalPlatformSession(auth.accessToken))
const addressOf = key => `${localePath(`/platform/projects/${projectId.value}/requirements`)}?caso=${key}`
const linkOf = key => globalThis.location.origin + addressOf(key)
/** Coming back from a report opens its case. Only the address changes: nothing moves before leaving. */
const remember = key => router.options.history.replace(addressOf(key))
// The client is who files reports, while that section is available for them. A case is tested in staging.
const reportOf = computed(() => {
  const path = `/platform/projects/${projectId.value}/bugs`
  return auth.isClient && features.routeAllowed(path) ? title => localePath({ path, query: { title, environment: 'staging' } }) : null
})
useHead({ title: () => `${t('requirementOutline.title')} | Project App` })
</script>

<template>
  <ProjectShell>
    <ProjectRequirements v-if="projectId && auth.isAuthenticated" :key="projectId" :api="api" :personal="personal"
      :focus="String(route.query.caso || '')" :link-of="linkOf" :report-of="reportOf" @leave="remember" />
  </ProjectShell>
</template>
