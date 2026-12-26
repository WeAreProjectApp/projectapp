<script setup>
import BaseActionButton from '~/components/base/BaseActionButton.vue'
import { useClipboardFeedback } from '~/composables/useClipboardFeedback'

const props = defineProps({
  text: { type: String, required: true },
  kind: { type: String, default: 'value' },
})
const { t } = useI18n()
const { copyText, feedbackFor } = useClipboardFeedback()
const copy = () => copyText({
  text: props.text, successLabel: t('requirementOutline.copy.done'), errorLabel: t('requirementOutline.copy.failed'),
})
</script>

<template>
  <BaseActionButton
    action="copy"
    :label="t('requirementOutline.copy.' + kind)"
    :tooltip="t('requirementOutline.copy.' + kind)"
    :status-label="feedbackFor().label"
    :status-tone="feedbackFor().tone"
    :data-testid="'requirement-copy-' + kind"
    @click="copy"
  />
</template>
