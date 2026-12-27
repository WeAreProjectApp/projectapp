<script setup>
/** What the team does about one case from the delivery: read the answer, reply, and go to the discovery to change it. */
import { computed, ref, useId } from 'vue'
import BaseBadge from '~/components/base/BaseBadge.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCheckbox from '~/components/base/BaseCheckbox.vue'
import BaseFormField from '~/components/base/BaseFormField.vue'
import BaseTextarea from '~/components/base/BaseTextarea.vue'
import RequirementVersions from '~/components/panel/proposal/RequirementVersions.vue'
import { usePlatformDeliveryStore } from '~/stores/platform-delivery'
import { formatDateTime } from '~/utils/formatDate'
import { proposalSectionQuery } from '~/utils/proposalNavigation'

const props = defineProps({
  requirement: { type: Object, required: true },
  /** Its row in the workspace: messages, documents and the stage it is in. */
  place: { type: Object, default: null },
  projectId: { type: [Number, String], required: true },
})
const emit = defineEmits(['historical'])
const { t, locale } = useI18n()
const localePath = useLocalePath()
const store = usePlatformDeliveryStore()
const id = useId()
const replying = ref(false)
const history = ref(false)
const text = ref('')
const internal = ref(false)
const error = ref('')
const state = computed(() => props.requirement.delivery)
const answer = computed(() => state.value.answer)
const messages = computed(() => props.place?.messages || [])
const day = value => formatDateTime(value, { locale: locale.value.startsWith('en') ? 'en' : 'es' })
/** The text and the data belong to the discovery, so whoever wants to change them goes there. */
const source = computed(() => localePath({ path: `/panel/proposals/${props.requirement.proposal_id}/edit`, query: { ...proposalSectionQuery('requirements-discovery'), caso: props.requirement.key } }))

async function reply() {
  if (!text.value.trim()) { error.value = t('platformDelivery.messageRequired'); return }
  const result = await store.sendMessage({ level: 'requirement', target_id: state.value.requirement_id, message: text.value.trim(), is_internal: internal.value })
  if (!result.success) { error.value = result.message || t('platformDelivery.actionError'); return }
  replying.value = false
  text.value = error.value = ''
  internal.value = false
}
async function leaveOut() {
  const result = await store.leaveOut([state.value.requirement_id])
  if (!result.success) error.value = result.message || t('platformDelivery.actionError')
}
</script>

<template>
  <section class="space-y-4 border-t border-border-default pt-5" data-testid="delivery-case-team">
    <div v-if="answer" class="space-y-2" data-testid="delivery-case-answer">
      <p><strong class="font-semibold">{{ t(`platformDelivery.cases.team.did.${answer.decision}`, { name: answer.by }) }}:</strong> {{ day(answer.at) }}
        <BaseBadge v-if="answer.is_external" class="ml-1">{{ t('platformDelivery.externalApproval') }}</BaseBadge></p>
      <blockquote v-if="answer.message" class="space-y-1 border-l-4 border-border-default pl-3">
        <p class="text-text-muted">{{ t('platformDelivery.cases.team.reason') }}</p>
        <p class="whitespace-pre-line [overflow-wrap:anywhere]">{{ answer.message }}</p>
      </blockquote>
    </div>
    <blockquote v-for="message in messages" :key="message.id" class="space-y-1 border-l-4 pl-3" :class="message.is_internal ? 'border-warning-strong' : 'border-primary'" data-testid="delivery-case-message">
      <p class="text-text-muted">{{ message.actor_name }} · {{ day(message.created_at) }}<template v-if="message.is_internal"> · {{ t('platformDelivery.internalMessage') }}</template></p>
      <p class="whitespace-pre-line [overflow-wrap:anywhere]">{{ message.message }}</p>
    </blockquote>

    <form v-if="replying" class="space-y-3" @submit.prevent="reply">
      <BaseFormField :label="t('platformDelivery.cases.team.replyLabel')" :for="id" required :error="error">
        <BaseTextarea :id="id" v-model="text" :rows="3" :error="Boolean(error)" data-testid="delivery-case-reply-text" />
      </BaseFormField>
      <BaseCheckbox v-model="internal">{{ t('platformDelivery.internalMessage') }}</BaseCheckbox>
      <div class="flex flex-wrap gap-2">
        <BaseButton type="submit" size="sm" :loading="store.isUpdating" data-testid="delivery-case-reply-send">{{ t('platformDelivery.send') }}</BaseButton>
        <BaseButton size="sm" variant="ghost" @click="replying = false">{{ t('platformDelivery.cancel') }}</BaseButton>
      </div>
    </form>
    <p v-else-if="error" role="alert" class="text-danger-strong">{{ error }}</p>
    <p v-if="state.locked" class="text-text-muted" data-testid="delivery-case-locked">{{ t('platformDelivery.cases.team.locked') }}</p>
    <div class="flex flex-wrap items-center gap-2">
      <BaseButton v-if="!replying && state.status !== 'pending'" size="sm" variant="secondary" data-testid="delivery-case-reply" @click="replying = true">{{ t('platformDelivery.cases.team.reply') }}</BaseButton>
      <BaseButton as="NuxtLink" :to="source" size="sm" variant="secondary" data-testid="delivery-case-source">{{ t(state.locked ? 'platformDelivery.cases.team.newVersion' : 'platformDelivery.cases.team.edit') }}</BaseButton>
      <BaseButton v-if="state.status === 'in_review' && place" size="sm" variant="ghost" :data-testid="`delivery-case-historical-${state.requirement_id}`" @click="emit('historical', place)">{{ t('platformDelivery.cases.team.historical') }}</BaseButton>
      <BaseButton v-if="state.locked || state.version > 1" size="sm" variant="ghost" :aria-label="t('platformDelivery.cases.team.versionsOf', { code: requirement.id })" data-testid="delivery-case-versions" @click="history = true">{{ t('platformDelivery.cases.team.versions') }}</BaseButton>
      <BaseButton v-if="state.status === 'pending'" size="sm" variant="ghost" :loading="store.isUpdating" data-testid="delivery-case-leave-out" @click="leaveOut">{{ t('platformDelivery.cases.team.leaveOut') }}</BaseButton>
    </div>
    <RequirementVersions v-if="history" :requirement="requirement" :read="() => store.readVersions(state.requirement_id)" @close="history = false" />
  </section>
</template>
