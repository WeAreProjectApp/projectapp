<script setup>
/**
 * A test password. It never travels with the page: it is requested when somebody
 * wants to see it or copy it, and it is covered again after a while.
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import BaseActionButton from '~/components/base/BaseActionButton.vue'
import { useClipboardFeedback } from '~/composables/useClipboardFeedback'
import { copyPending } from '~/utils/copyPending'

const VISIBLE_FOR = 30000
// Always the same length: it says nothing about the real one.
const COVER = '********'

const props = defineProps({
  id: { type: String, required: true },
  /** Asks the server for one password. Without it, this session cannot see them. */
  reveal: { type: Function, default: null },
})
const { t } = useI18n()
const { copyText, feedbackFor } = useClipboardFeedback()
const secret = ref('')
const busy = ref(false)
const failed = ref(false)
let request = 0
let timer

function cover() {
  request += 1
  secret.value = ''
  busy.value = false
  clearTimeout(timer)
}

async function toggle() {
  if (secret.value) return cover()
  if (busy.value) return
  const current = ++request
  busy.value = true
  failed.value = false
  try {
    const password = await props.reveal(props.id)
    if (current !== request) return
    secret.value = password
    timer = setTimeout(cover, VISIBLE_FOR)
  } catch {
    if (current === request) failed.value = true
  } finally {
    if (current === request) busy.value = false
  }
}

const copy = () => {
  failed.value = false
  return copyText({
    write: () => copyPending(secret.value ? Promise.resolve(secret.value) : props.reveal(props.id)),
    successLabel: t('requirementOutline.copy.done'), errorLabel: t('requirementOutline.copy.failed'),
  })
}

const onVisibility = () => { if (document.hidden) cover() }
watch(() => props.id, cover)
onMounted(() => document.addEventListener('visibilitychange', onVisibility))
onBeforeUnmount(() => {
  cover()
  document.removeEventListener('visibilitychange', onVisibility)
})
</script>

<template>
  <div class="min-w-0">
    <p class="flex min-w-0 flex-wrap items-center gap-x-1">
      <span class="mr-1 text-text-muted">{{ t('requirementOutline.password.label') }}</span>
      <code v-if="secret" class="rounded border border-border-default bg-surface px-1.5 py-0.5 [overflow-wrap:anywhere]" data-testid="requirement-password">{{ secret }}</code>
      <span v-else class="tracking-widest" :class="{ 'motion-safe:animate-pulse': busy }" data-testid="requirement-password-covered">
        <span aria-hidden="true">{{ COVER }}</span><span class="sr-only">{{ t('requirementOutline.password.hidden') }}</span>
      </span>
      <template v-if="reveal">
        <!-- Below, so that the hint never hides the email above. Not «loading»: a button disabled under the pointer keeps its hint open. -->
        <BaseActionButton
          :action="secret ? 'hide' : 'view'"
          :label="t(secret ? 'requirementOutline.password.hide' : 'requirementOutline.password.show')"
          :tooltip="t(secret ? 'requirementOutline.password.hide' : 'requirementOutline.password.show')"
          :aria-busy="busy"
          tooltip-position="bottom"
          data-testid="requirement-password-toggle"
          @click="toggle"
        />
        <BaseActionButton
          action="copy"
          :label="t('requirementOutline.copy.password')"
          :tooltip="t('requirementOutline.copy.password')"
          :status-label="feedbackFor().label"
          :status-tone="feedbackFor().tone"
          tooltip-position="bottom"
          data-testid="requirement-copy-password"
          @click="copy"
        />
      </template>
    </p>
    <p v-if="!reveal" class="text-xs text-text-muted">{{ t('requirementOutline.password.ownSession') }}</p>
    <p v-if="failed" role="alert" class="text-xs text-danger-strong">{{ t('requirementOutline.password.failed') }}</p>
  </div>
</template>
