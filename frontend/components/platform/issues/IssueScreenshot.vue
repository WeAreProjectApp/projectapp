<template>
  <div>
    <!-- icon-interaction-feedback: allow-custom -- full screenshot preview link, not an icon control. -->
    <a v-if="source" :href="source" target="_blank" class="block overflow-hidden rounded-xl border border-border-default transition hover:border-border-default dark:hover:border-white/15">
      <img :src="source" :alt="t('platformIssues.screenshot')" class="w-full object-contain" style="max-height: 300px" />
    </a>
    <p v-else-if="failed" role="alert" class="text-xs text-danger-strong">{{ t('platformIssues.screenshotError') }}</p>
    <p v-else class="text-xs text-text-muted">{{ t('platformIssues.screenshotLoading') }}</p>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { usePlatformApi } from '~/composables/usePlatformApi'

const props = defineProps({ url: { type: String, required: true } })
const { t } = useI18n()
const source = ref('')
const failed = ref(false)
let wanted = ''

function release() {
  if (source.value) URL.revokeObjectURL(source.value)
  source.value = ''
}

// The route asks for the session, which travels in a header that a plain <img>
// does not send: the image is fetched here and shown from memory.
watch(() => props.url, async (url) => {
  wanted = url
  release()
  failed.value = false
  try {
    const { data } = await usePlatformApi().get(url, { responseType: 'blob', baseURL: '' })
    if (wanted === url) source.value = URL.createObjectURL(data)
  } catch {
    if (wanted === url) failed.value = true
  }
}, { immediate: true })

onBeforeUnmount(() => {
  wanted = ''
  release()
})
</script>
