<script setup>
/** What the client answers about one case, inside the case, or what he answered and what happens next. */
import { computed, nextTick, ref, useId, watch } from 'vue'
import BaseAlert from '~/components/base/BaseAlert.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseFormField from '~/components/base/BaseFormField.vue'
import BaseTextarea from '~/components/base/BaseTextarea.vue'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import VoiceReportInput from '~/components/platform/VoiceReportInput.vue'
import DeliveryCaseSaid from './DeliveryCaseSaid.vue'

const OPTIONS = ['approved', 'objected', 'rejected']

const props = defineProps({
  requirement: { type: Object, required: true },
  projectId: { type: [Number, String], required: true },
  /** What he already wrote, kept outside so that closing the case or leaving the page does not lose it. */
  draft: { type: Object, required: true },
  /** What the team wrote in this case. */
  messages: { type: Array, default: () => [] },
  saving: Boolean,
  error: { type: String, default: '' },
  /** He had already answered it somewhere else. */
  told: { type: String, default: '' },
  /** He has just answered. */
  answered: Boolean,
  hasNext: Boolean,
  /** Address to report a problem with this case, for whoever can. */
  report: { type: [String, Object], default: '' },
})
const emit = defineEmits(['submit', 'next', 'leave'])
const { t } = useI18n()
const id = useId()
const missing = ref('')
const reason = ref(null)
const result = ref(null)
const place = computed(() => props.requirement.delivery)
const waiting = computed(() => place.value.status === 'in_review')
/** What happened with his answer takes the focus and offers the next case. */
const news = computed(() => (props.answered ? t(`platformDelivery.cases.answer.saved.${place.value.status}`) : props.told))
const needsReason = computed(() => props.draft.decision && props.draft.decision !== 'approved')

/** The mark of the text that is on the page is the one that travels. If it moved, whatever he chose was about another text. */
function read() {
  const mark = { version: place.value.version, edition: place.value.edition }
  const { seen } = props.draft
  if (seen && (seen.version !== mark.version || seen.edition !== mark.edition)) {
    props.draft.decision = ''
    props.draft.changed = true
  }
  props.draft.seen = mark
}
read()
watch(() => [place.value.version, place.value.edition], read)
watch(() => props.draft.decision, () => { missing.value = '' })
watch(news, async (now) => { if (now) { await nextTick(); result.value?.focus() } }, { immediate: true })

async function submit() {
  missing.value = !props.draft.decision ? 'choose' : needsReason.value && !props.draft.message.trim() ? 'reason' : ''
  if (missing.value === 'reason') { await nextTick(); reason.value?.querySelector('textarea')?.focus() }
  if (!missing.value) emit('submit')
}
</script>

<template>
  <section class="space-y-4 border-t border-border-default pt-5" data-testid="delivery-answer" data-tour="delivery-result">
    <form v-if="waiting" class="space-y-4" @submit.prevent="submit">
      <BaseAlert v-if="draft.changed" variant="warning" role="alert" data-testid="delivery-answer-changed">
        <p>{{ t('platformDelivery.cases.answer.changed') }}</p>
      </BaseAlert>
      <fieldset class="space-y-2" :aria-describedby="missing === 'choose' ? id + 'choose' : undefined">
        <legend class="mb-2 flex items-center gap-1">
          <span class="font-semibold">{{ t('platformDelivery.cases.answer.question') }}</span>
          <PlatformHint :about="t('platformDelivery.cases.answer.question')" :text="t('platformDelivery.cases.answer.help')" />
        </legend>
        <label v-for="option in OPTIONS" :key="option" class="flex cursor-pointer items-start gap-3 rounded-xl border bg-surface p-3 hover:bg-surface-raised has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-focus-ring"
          :class="draft.decision === option ? 'border-primary' : 'border-border-default'">
          <input v-model="draft.decision" type="radio" :name="id" :value="option" class="mt-1 h-4 w-4 shrink-0 accent-primary" :data-testid="`delivery-answer-${option}`" @change="draft.changed = false">
          <span class="min-w-0"><strong class="block font-semibold">{{ t(`platformDelivery.cases.answer.options.${option}`) }}</strong>
            <span class="block text-text-muted">{{ t(`platformDelivery.cases.answer.means.${option}`) }}</span></span>
        </label>
      </fieldset>
      <p v-if="missing === 'choose'" :id="id + 'choose'" role="alert" class="text-danger-strong">{{ t('platformDelivery.cases.answer.choose') }}</p>

      <div v-if="needsReason" ref="reason" class="space-y-3">
        <BaseFormField :label="t('platformDelivery.cases.answer.why')" :for="id + 'why'" required :error="missing === 'reason' ? t('platformDelivery.cases.answer.whyRequired') : ''">
          <BaseTextarea :id="id + 'why'" v-model="draft.message" :rows="3" :error="missing === 'reason'" data-testid="delivery-answer-why" @input="missing = ''" />
        </BaseFormField>
        <VoiceReportInput :project-id="projectId" :stage-id="place.stage_id" :requirement-id="place.requirement_id" scenario="stage_observation" @apply="draft.message = $event.message" />
        <p v-if="report" class="text-text-muted">{{ t('platformDelivery.cases.answer.showIt') }}{{ ' ' }}
          <NuxtLink :to="report" class="font-medium text-text-brand underline" data-testid="delivery-answer-report" @click="emit('leave')">{{ t('platformDelivery.cases.answer.reportWithImage') }}</NuxtLink></p>
      </div>
      <p v-if="error" role="alert" class="text-danger-strong">{{ error }}</p>
      <BaseButton type="submit" :loading="saving" data-testid="delivery-answer-save">{{ t('platformDelivery.cases.answer.save') }}</BaseButton>
    </form>

    <div v-else ref="result" tabindex="-1" class="space-y-3 outline-none" :role="news ? 'status' : undefined" data-testid="delivery-answer-result">
      <p v-if="news" class="font-semibold" :class="{ 'text-success-strong': answered }">{{ news }}</p>
      <DeliveryCaseSaid :answer="place.answer" :messages="messages" />
      <p v-if="place.status !== 'approved'" class="text-text-muted">{{ t('platformDelivery.cases.answer.willTell') }}</p>
      <div class="flex flex-wrap items-center gap-3">
        <BaseButton v-if="news && hasNext" data-testid="delivery-answer-next" @click="emit('next')">{{ t('platformDelivery.cases.answer.next') }}</BaseButton>
        <NuxtLink v-if="report && place.status === 'approved'" :to="report" class="text-sm font-medium text-text-brand underline" data-testid="delivery-answer-report" @click="emit('leave')">{{ t('platformDelivery.cases.answer.report') }}</NuxtLink>
      </div>
    </div>
  </section>
</template>
