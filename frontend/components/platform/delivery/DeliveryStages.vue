<script setup>
/** The deliveries that come from the discovery, one line each: how it is doing, what moved and what to do with it. */
import { computed, ref } from 'vue'
import BaseBadge from '~/components/base/BaseBadge.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseModal from '~/components/base/BaseModal.vue'
import DeliveryClosureEmail from './DeliveryClosureEmail.vue'

const props = defineProps({
  stages: { type: Array, required: true },
  /** Cases that no delivery has yet, by phase: { proposal_id, title, count }. */
  undelivered: { type: Array, default: () => [] },
  busy: Boolean,
})
const emit = defineEmits(['prepare', 'publish', 'copy'])
const { t } = useI18n()
const closing = ref(null)
const waiting = computed(() => props.undelivered.reduce((total, phase) => total + phase.count, 0))
const live = stage => stage.requirements.filter(row => !row.case?.withdrawn)
/** Something is new, was corrected or was answered with a comment: another round takes it to the client. */
const needsRound = stage => stage.editorial_status !== 'published' || live(stage).some(row => ['pending', 'objected', 'rejected'].includes(row.review_status))
const moved = stage => ['new', 'changed', 'withdrawn'].filter(name => stage.moves?.[name])
  .map(name => t(`platformDelivery.cases.stages.moves.${name}`, { n: stage.moves[name] }, stage.moves[name]))
const canClose = stage => stage.status === 'approved' && live(stage).length > 0
</script>

<template>
  <section class="space-y-4 rounded-xl border border-border-default bg-surface-raised p-4 text-sm text-text-default sm:p-5" data-testid="delivery-stages">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="min-w-0 space-y-1">
        <h3 class="text-base font-semibold">{{ t('platformDelivery.cases.stages.title') }}</h3>
        <p v-if="waiting" class="text-text-muted" data-testid="delivery-undelivered">{{ t('platformDelivery.cases.stages.waiting', { n: waiting }, waiting) }}</p>
      </div>
      <BaseButton v-if="waiting" size="sm" :loading="busy" data-testid="delivery-prepare" @click="emit('prepare')">{{ t('platformDelivery.cases.stages.prepare') }}</BaseButton>
    </div>
    <article v-for="stage in stages" :key="stage.id" :id="`stage-${stage.id}`" class="space-y-3 rounded-xl border border-border-default bg-surface p-4" :data-testid="`delivery-stage-${stage.id}`">
      <div class="flex flex-wrap items-start justify-between gap-2">
        <h4 class="min-w-0 font-semibold [overflow-wrap:anywhere]">{{ stage.title }}</h4>
        <span class="flex flex-wrap gap-2">
          <BaseBadge :variant="stage.editorial_status === 'published' ? 'info' : 'neutral'">{{ t(`platformDelivery.status.${stage.editorial_status}`) }}</BaseBadge>
          <BaseBadge v-if="stage.publication_id" :variant="stage.status === 'approved' ? 'success' : 'warning'">{{ t(`platformDelivery.status.${stage.status || 'pending'}`) }}</BaseBadge>
        </span>
      </div>
      <ul class="space-y-1 text-text-muted">
        <li>{{ t('requirementOutline.results', { n: live(stage).length }, live(stage).length) }}</li>
        <li v-for="line in moved(stage)" :key="line" class="text-text-default">{{ line }}</li>
        <li v-if="stage.closure_emails">{{ t('platformDelivery.cases.stages.closureEmails', { n: stage.closure_emails }, stage.closure_emails) }}</li>
      </ul>
      <div class="flex flex-wrap gap-2">
        <BaseButton v-if="needsRound(stage) && live(stage).length" size="sm" :loading="busy" :data-testid="`delivery-publish-${stage.id}`" @click="emit('publish', stage)">{{ t(stage.publication_id ? 'platformDelivery.reopenRound' : 'platformDelivery.publish') }}</BaseButton>
        <BaseButton v-if="canClose(stage) || stage.closure_emails" size="sm" variant="secondary" :data-testid="`delivery-closure-email-open-${stage.id}`" @click="closing = stage">{{ t('platformDelivery.closureEmail.open') }}</BaseButton>
        <BaseButton v-if="stage.publication_id" size="sm" variant="ghost" @click="emit('copy', stage)">{{ t('platformDelivery.copyLink') }}</BaseButton>
      </div>
    </article>
    <BaseModal v-if="closing" :model-value="true" kind="detail" :close-on-backdrop="!busy" :close-on-esc="!busy" @update:model-value="!$event && (closing = null)">
      <div class="min-w-0 space-y-5 p-4 panel-portrait:p-6">
        <h2 class="break-words text-lg font-semibold text-text-default">{{ t('platformDelivery.closureEmail.title') }} · {{ closing.title }}</h2>
        <DeliveryClosureEmail :stage="closing" is-admin @cancel="closing = null" />
      </div>
    </BaseModal>
  </section>
</template>
