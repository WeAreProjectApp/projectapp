<script setup>
/** A question mark beside a name. It says, in a sentence or two, what that is and what it is for. */
import { useId } from 'vue'
import { QuestionMarkCircleIcon } from '@heroicons/vue/24/outline'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseTooltip from '~/components/base/BaseTooltip.vue'

defineProps({
  /** What it explains, as the page names it. */
  about: { type: String, required: true },
  text: { type: String, required: true },
})
const { t } = useI18n()
const id = useId()
</script>

<template>
  <BaseTooltip floating position="bottom" width="w-[min(20rem,calc(100vw-1rem))]" min-width="min-w-0" root-class="-my-3 inline-flex shrink-0" trigger-class="inline-flex">
    <template #trigger>
      <BaseButton type="button" variant="ghost" size="sm" icon-only :native-title="false"
        :aria-label="t('platformHelp.about', { name: about })" :aria-describedby="id" data-testid="platform-hint">
        <QuestionMarkCircleIcon class="h-4 w-4 text-text-muted" aria-hidden="true" />
      </BaseButton>
      <!-- Always in the page, so that a screen reader has it without opening anything. -->
      <span :id="id" hidden>{{ text }}</span>
    </template>
    <span data-testid="platform-hint-text">{{ text }}</span>
  </BaseTooltip>
</template>
