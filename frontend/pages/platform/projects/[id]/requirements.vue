<script setup>
import { computed } from 'vue'
import ProjectShell from '~/components/platform/projects/ProjectShell.vue'
import ProjectRequirements from '~/components/platform/requirements/ProjectRequirements.vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformFeaturesStore } from '~/stores/platform-features'
import { usePlatformApi } from '~/composables/usePlatformApi'
import { createPlatformOutlineApi } from '~/services/requirementOutlineApi'
import { hasPersonalPlatformSession } from '~/services/projectCollaborationSession'

definePageMeta({ middleware: ['platform-auth'], layout: 'platform' })
const route = useRoute()
const localePath = useLocalePath()
const auth = usePlatformAuthStore()
const features = usePlatformFeaturesStore()
const { t } = useI18n()
const projectId = computed(() => Number(route.params.id))
const transport = usePlatformApi()
const api = computed(() => createPlatformOutlineApi(transport, projectId.value))
const personal = computed(() => auth.isAuthenticated && hasPersonalPlatformSession(auth.accessToken))
const linkOf = key => `${globalThis.location.origin}${localePath(`/platform/projects/${projectId.value}/requirements`)}?caso=${key}`
// The client is who files reports, while that section is available for them.
const reportOf = computed(() => {
  const path = `/platform/projects/${projectId.value}/bugs`
  return auth.isClient && features.routeAllowed(path) ? title => localePath({ path, query: { title } }) : null
})
useHead({ title: () => `${t('requirementOutline.title')} | Project App` })
</script>

<template>
  <ProjectShell>
    <ProjectRequirements v-if="projectId && auth.isAuthenticated" :key="projectId" :api="api" :personal="personal"
      :focus="String(route.query.caso || '')" :link-of="linkOf" :report-of="reportOf" />
  </ProjectShell>
</template>
