<script setup>
/** How far it goes. The three numbers always add up to every published case. */
import { computed } from 'vue'
import BaseButton from '~/components/base/BaseButton.vue'

const props = defineProps({
  /** { approved, client, team, total } */
  count: { type: Object, required: true },
  team: Boolean,
})
const emit = defineEmits(['next'])
const { t } = useI18n()
const turn = computed(() => (props.team ? 'team' : 'client'))
const parts = computed(() => ['approved', 'client', 'team'].filter(name => name === 'approved' || props.count[name]).map(name => ({
  name, text: t(`platformDelivery.cases.progress.${props.team ? 'forTeam' : 'forClient'}.${name}`, { n: props.count[name] }, props.count[name]),
})))
const share = computed(() => (props.count.total ? Math.round((props.count.approved / props.count.total) * 100) : 0))
</script>

<template>
  <section class="space-y-3 rounded-xl border border-border-default bg-surface-raised p-4 text-sm text-text-default" data-testid="delivery-progress" data-tour="delivery-progress">
    <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
      <h3 class="text-base font-semibold">{{ t(team ? 'platformDelivery.cases.progress.titleTeam' : 'platformDelivery.cases.progress.title') }}</h3>
      <BaseButton v-if="count[turn]" size="sm" data-testid="delivery-next-case" :data-tour="team ? undefined : 'delivery-next'" @click="emit('next')">{{ t(team ? 'platformDelivery.cases.progress.nextTeam' : 'platformDelivery.cases.progress.next') }}</BaseButton>
    </div>
    <div class="h-2 overflow-hidden rounded-full bg-border-default" aria-hidden="true"><div class="h-full rounded-full bg-success-strong" :style="{ width: `${share}%` }" /></div>
    <p data-testid="delivery-progress-text"><template v-for="(part, index) in parts" :key="part.name">{{ index ? ' · ' : '' }}<component :is="index ? 'span' : 'strong'" :class="{ 'font-semibold': !index }">{{ part.text }}</component></template></p>
  </section>
</template>
