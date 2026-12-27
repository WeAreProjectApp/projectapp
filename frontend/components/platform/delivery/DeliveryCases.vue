<script setup>
/**
 * The cases of a project the way they were written, each one with its state. The client answers inside each case;
 * the team follows the same reading and reacts there. The text and the data always come from the discovery.
 */
import { computed, inject, nextTick, onBeforeUnmount, reactive, ref } from 'vue'
import BaseButton from '~/components/base/BaseButton.vue'
import PlatformGuide from '~/components/platform/PlatformGuide.vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import { usePlatformDeliveryStore } from '~/stores/platform-delivery'
import { usePlatformHelpStore } from '~/stores/platform-help'
import { nextCase, progressOf } from '~/utils/deliveryCases'
import DeliveryCaseAnswer from './DeliveryCaseAnswer.vue'
import DeliveryCaseSaid from './DeliveryCaseSaid.vue'
import DeliveryCaseTeam from './DeliveryCaseTeam.vue'
import DeliveryProgress from './DeliveryProgress.vue'

const props = defineProps({
  outline: { type: Object, required: true },
  projectId: { type: [Number, String], required: true },
  team: Boolean,
  reveal: { type: Function, default: null },
  focus: { type: String, default: '' },
  linkOf: { type: Function, default: null },
  /** Gives the address to report a problem with a case. Only for who can file it. */
  reportOf: { type: Function, default: null },
  /** Reads the cases again, after something happened to one of them. It answers whether that one is still here. */
  reload: { type: Function, required: true },
})
const emit = defineEmits(['leave', 'answered', 'historical'])
const { t } = useI18n()
const store = usePlatformDeliveryStore()
const help = usePlatformHelpStore()
const reading = ref(null)
const saving = ref('')
const answered = ref('')
const errors = reactive({})
const told = reactive({})
const count = computed(() => progressOf(props.outline.requirements))
const turn = computed(() => (props.team ? 'team' : 'client'))
/** Messages and documents of each case, which the workspace keeps by its place in the delivery. */
const places = computed(() => new Map(store.stages.flatMap(stage => stage.requirements.map(row => [row.id, { ...row, stage }]))))
const messagesOf = row => places.value.get(row.delivery?.requirement_id)?.messages || []
const more = row => Boolean(nextCase(props.outline, props.outline.dimensions[0], { turn: turn.value, after: row.key }))
const tourTaken = computed(() => help.tours.some(tour => tour.context === 'delivery' && tour.status === 'completed'))
const guide = computed(() => ['open', 'use', 'follow', 'answer', 'again'].map(name => ({ text: t(`platformDelivery.cases.guide.${name}`) })))

/** What may have happened to a case while he was answering it. The page is read again, so that it says the same as the notice. */
const MEANWHILE = ['case_changed', 'case_withdrawn', 'approved_frozen', 'review_round_closed']
async function answer(row) {
  const place = row.delivery
  saving.value = row.key
  errors[row.key] = told[row.key] = ''
  const result = await store.answerCase(place, store.caseDraft(place.requirement_id))
  const here = MEANWHILE.includes(result.code) ? await props.reload(row.key, result.message).catch(() => null) : null
  saving.value = ''
  if (result.success) {
    emit('answered', result.data.result.cases)
    answered.value = row.key
  } else if (here === null) {
    errors[row.key] = result.message || t('platformDelivery.actionError')
  } else if (here && result.code === 'case_changed') {
    // What he read is no longer the text: he goes to the new one, and his words stay where they were.
    await nextTick()
    await reading.value?.goTo(row.key)
  } else if (here) {
    told[row.key] = result.message
  }
}
/** What the client does not see yet can leave its draft, a whole group at once. «Preparar entrega» brings it back. */
const unpublished = node => [...node.requirements, ...node.references].filter(row => row.delivery?.status === 'pending').map(row => row.delivery.requirement_id)
const groupError = reactive({})
async function leaveOut(node) {
  const result = await store.leaveOut(unpublished(node))
  groupError[node.key] = result.success ? '' : result.message || t('platformDelivery.actionError')
}
const goNext = (options = {}) => reading.value?.goNext(options)
/** Each step of the guided tour points to something of an open case, so the page opens the next one before it starts. */
const forget = inject('platformHelp', null)?.tour.prepareFor('delivery', async () => { if (!props.team) await goNext() })
onBeforeUnmount(() => forget?.())
defineExpose({ goNext })
</script>

<template>
  <div class="min-w-0 space-y-6" data-testid="delivery-cases">
    <PlatformGuide v-if="!team" name="delivery-cases" :title="t('platformDelivery.cases.guide.title')" :lines="guide" numbered :known="tourTaken" />
    <DeliveryProgress :count="count" :team="team" @next="goNext()" />
    <RequirementOutline ref="reading" :outline="outline" :reveal="reveal" :focus="focus" :link-of="linkOf" :turn="turn" :team="team" :help="!team">
      <template v-if="!team" #case-tools="{ requirement }">
        <DeliveryCaseSaid v-if="requirement.delivery?.status === 'in_review'" :answer="requirement.delivery.answer" :messages="messagesOf(requirement)" again />
      </template>
      <template #case-answer="{ requirement }">
        <DeliveryCaseTeam v-if="team" :requirement="requirement" :place="places.get(requirement.delivery.requirement_id)" :project-id="projectId"
          @historical="emit('historical', $event)" />
        <DeliveryCaseAnswer v-else-if="requirement.delivery" :requirement="requirement" :project-id="projectId" :draft="store.caseDraft(requirement.delivery.requirement_id)"
          :messages="messagesOf(requirement)" :saving="saving === requirement.key" :error="errors[requirement.key]" :told="told[requirement.key]" :answered="answered === requirement.key" :has-next="more(requirement)"
          :report="reportOf ? reportOf(requirement) : ''" @submit="answer(requirement)" @next="goNext({ after: requirement.key })" @leave="emit('leave', requirement.key)" />
      </template>
      <template v-if="team" #node-end="{ node }">
        <div v-if="unpublished(node).length > 1" class="space-y-2">
          <BaseButton size="sm" variant="ghost" textPolicy="wrap" :loading="store.isUpdating" :data-testid="`delivery-group-leave-out-${node.key ?? 'none'}`" @click="leaveOut(node)">
            {{ t('platformDelivery.cases.team.leaveGroupOut', { n: unpublished(node).length }) }}
          </BaseButton>
          <p v-if="groupError[node.key]" role="alert" class="text-sm text-danger-strong">{{ groupError[node.key] }}</p>
        </div>
      </template>
    </RequirementOutline>
  </div>
</template>
