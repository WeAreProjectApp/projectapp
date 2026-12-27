<script setup>
/** How a requirement is doing and, beside it, who has to move now. */
import { computed } from 'vue'
import BaseBadge from '~/components/base/BaseBadge.vue'
import { turnOf } from '~/utils/deliveryCases'

const props = defineProps({
  status: { type: String, required: true },
  /** The team reads the same state from the other side. */
  team: Boolean,
})
const { t } = useI18n()
const TONES = { approved: 'success', in_review: 'info', objected: 'warning', rejected: 'danger' }
const next = computed(() => {
  const turn = turnOf(props.status)
  return turn && t(`requirementOutline.turn.${props.team ? 'team' : 'client'}.${turn}`)
})
</script>

<template>
  <span class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1" data-testid="requirement-state">
    <BaseBadge :variant="TONES[status] || 'neutral'">{{ t('requirementOutline.state.' + status) }}</BaseBadge>{{ ' ' }}
    <span v-if="next" class="text-xs text-text-muted">{{ next }}</span>
  </span>
</template>
