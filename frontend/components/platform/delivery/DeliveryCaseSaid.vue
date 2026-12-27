<script setup>
/** What the client said the last time about a case and what the team wrote in it since then. */
import { computed, useId } from 'vue'
import { formatDate } from '~/utils/formatDate'

const props = defineProps({
  answer: { type: Object, default: null },
  /** What the team wrote in the case. What came before his answer belongs to a round that already ended. */
  messages: { type: Array, default: () => [] },
  /** The case waits for him again: this goes first, so that he knows why it came back and what to look at. */
  again: Boolean,
})
const { t, locale } = useI18n()
const id = useId()
const day = value => formatDate(value, { locale: locale.value.startsWith('en') ? 'en' : 'es' })
/** An approval that is in review again is told with its new version. */
const said = computed(() => (props.again && props.answer?.decision === 'approved' ? null : props.answer))
const replies = computed(() => props.messages.filter(message => !props.answer || message.created_at >= props.answer.at))
</script>

<template>
  <section v-if="said || replies.length" class="space-y-3" :class="again && 'rounded-xl border border-border-default bg-surface-raised p-3 sm:p-4'" :aria-labelledby="again ? id : undefined" data-testid="delivery-case-said">
    <h6 v-if="again" :id="id" class="font-semibold">{{ t(said ? 'platformDelivery.cases.answer.before' : 'platformDelivery.cases.answer.teamWrote') }}</h6>
    <template v-if="said">
      <p><strong class="font-semibold">{{ t(`platformDelivery.cases.answer.did.${said.decision}`) }}:</strong> {{ day(said.at) }}</p>
      <blockquote v-if="said.message" class="space-y-1 border-l-4 border-border-default pl-3">
        <p class="text-text-muted">{{ t('platformDelivery.cases.answer.yourReason') }}</p>
        <p class="whitespace-pre-line [overflow-wrap:anywhere]">{{ said.message }}</p>
      </blockquote>
    </template>
    <blockquote v-for="message in replies" :key="message.id" class="space-y-1 border-l-4 border-primary pl-3" data-testid="delivery-answer-reply">
      <p class="text-text-muted"><template v-if="said">{{ t('platformDelivery.cases.answer.teamReply') }} · </template>{{ day(message.created_at) }}</p>
      <p class="whitespace-pre-line [overflow-wrap:anywhere]">{{ message.message }}</p>
    </blockquote>
    <p v-if="again && said" class="text-text-muted">{{ t('platformDelivery.cases.answer.again') }}</p>
  </section>
</template>
