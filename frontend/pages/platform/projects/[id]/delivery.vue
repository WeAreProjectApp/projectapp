<script setup>
import { computed } from 'vue'
import ProjectShell from '~/components/platform/projects/ProjectShell.vue'
import ProjectDeliveries from '~/components/platform/delivery/ProjectDeliveries.vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformFeaturesStore } from '~/stores/platform-features'
import { usePlatformProjectsStore } from '~/stores/platform-projects'
import { usePlatformApi } from '~/composables/usePlatformApi'
import { createPlatformOutlineApi } from '~/services/requirementOutlineApi'
import { hasPersonalPlatformSession } from '~/services/projectCollaborationSession'

// With a case in the address, the case decides where the page is, also on the way back.
definePageMeta({ layout: 'platform', middleware: ['platform-auth'], scrollToTop: to => !to.query.caso && !to.query.place })
const route = useRoute()
const router = useRouter()
const localePath = useLocalePath()
const auth = usePlatformAuthStore()
const features = usePlatformFeaturesStore()
const projects = usePlatformProjectsStore()
const { t } = useI18n()
const projectId = computed(() => Number(route.params.id))
const transport = usePlatformApi()
const api = computed(() => createPlatformOutlineApi(transport, projectId.value))
const personal = computed(() => auth.isAuthenticated && hasPersonalPlatformSession(auth.accessToken))
const addressOf = key => `${localePath(`/platform/projects/${projectId.value}/delivery`)}?caso=${key}`
const linkOf = key => globalThis.location.origin + addressOf(key)
/** Coming back from a report opens its case. Only the address changes: nothing moves before leaving. */
const remember = key => router.options.history.replace(addressOf(key))
// The client is who files reports, while that section is available for them.
const reportOf = computed(() => {
  const path = `/platform/projects/${projectId.value}/bugs`
  if (!auth.isClient || !features.routeAllowed(path)) return null
  // A case is tested in staging until its project is delivered. From then on, the form presets production by itself.
  const delivered = ['active', 'completed'].includes(projects.currentProject?.status)
  return row => localePath({ path, query: { from_req: row.delivery.requirement_id, title: row.title, ...(delivered ? {} : { environment: 'staging' }) } })
})
useHead({ title: () => `${t('platformDelivery.navigation')} | Project App` })
</script>

<template>
  <ProjectShell>
    <ProjectDeliveries v-if="projectId && auth.isAuthenticated" :key="projectId" :project-id="projectId" :api="api" :personal="personal"
      :focus="String(route.query.caso || '')" :place="Number(route.query.place) || null" :stage="Number(route.query.stage) || null" :link-of="linkOf" :report-of="reportOf" @leave="remember" />
  </ProjectShell>
</template>
