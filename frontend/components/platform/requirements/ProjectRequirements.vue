<script setup>
/** What the team shares with the client of a project, only to read. */
import { computed, ref, watch } from 'vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseEmptyState from '~/components/base/BaseEmptyState.vue'
import BaseSkeleton from '~/components/base/BaseSkeleton.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'

const props = defineProps({
  api: { type: Object, required: true },
  /** Passwords are only for the person who owns the session. */
  personal: Boolean,
  focus: { type: String, default: '' },
  linkOf: { type: Function, default: null },
})
const { t } = useI18n()
const outline = ref(null)
const state = ref('loading')
let request = 0
const reveal = computed(() => (props.personal ? props.api.reveal : null))

async function load() {
  const current = ++request
  state.value = 'loading'
  try {
    const result = await props.api.read()
    if (current !== request) return
    outline.value = result
    state.value = 'ready'
  } catch (error) {
    if (current === request) state.value = error.response?.status === 404 ? 'unavailable' : 'failed'
  }
}
watch(() => props.api, load, { immediate: true })
</script>

<template>
  <section class="min-w-0 space-y-6" aria-labelledby="project-requirements-title" data-testid="project-requirements">
    <header class="space-y-1">
      <h2 id="project-requirements-title" class="text-lg font-semibold text-text-default">{{ t('requirementOutline.title') }}</h2>
      <p class="text-sm text-text-muted">{{ t('requirementOutline.intro') }}</p>
    </header>
    <div v-if="state === 'loading'" role="status" class="space-y-3">
      <span class="sr-only">{{ t('requirementOutline.loading') }}</span>
      <BaseSkeleton v-for="line in 4" :key="line" variant="card" />
    </div>
    <BaseEmptyState v-else-if="state === 'unavailable'" :title="t('requirementOutline.unavailable')" data-testid="project-requirements-unavailable" />
    <div v-else-if="state === 'failed'" role="alert" class="flex flex-wrap items-center gap-3 text-sm text-danger-strong">
      <p>{{ t('requirementOutline.failed') }}</p>
      <BaseButton variant="secondary" size="sm" @click="load">{{ t('requirementOutline.retry') }}</BaseButton>
    </div>
    <RequirementOutline v-else :outline="outline" :reveal="reveal" :focus="focus" :link-of="linkOf" />
  </section>
</template>
