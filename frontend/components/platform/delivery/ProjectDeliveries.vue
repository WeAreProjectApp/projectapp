<script setup>
/**
 * «Entregas», the only place where the client tests. Whatever comes from the discovery is read by categories and
 * answered case by case. Deliveries written by hand keep their own page, whole or below the others.
 */
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { ChevronRightIcon } from '@heroicons/vue/24/outline'
import BaseAlert from '~/components/base/BaseAlert.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import BaseEmptyState from '~/components/base/BaseEmptyState.vue'
import BaseSkeleton from '~/components/base/BaseSkeleton.vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformDeliveryStore } from '~/stores/platform-delivery'
import { bringIntoView } from '~/utils/bringIntoView'
import DeliveryCases from './DeliveryCases.vue'
import DeliveryStages from './DeliveryStages.vue'
import DeliveryWorkspace from './DeliveryWorkspace.vue'

const props = defineProps({
  projectId: { type: [Number, String], required: true },
  api: { type: Object, required: true },
  /** Passwords are only for the person who owns the session. */
  personal: Boolean,
  /** Case that a link asks for. */
  focus: { type: String, default: '' },
  /** The same from the bell, which knows its place in the delivery and not its code. */
  place: { type: Number, default: null },
  /** Stage that an email asks for: its next case opens. */
  stage: { type: Number, default: null },
  linkOf: { type: Function, default: null },
  reportOf: { type: Function, default: null },
})
const emit = defineEmits(['leave'])
const { t, locale } = useI18n()
const switchLocalePath = useSwitchLocalePath()
const id = useId()
const auth = usePlatformAuthStore()
const store = usePlatformDeliveryStore()
const outline = ref(null)
const state = ref('loading')
const open = ref({ others: false, rest: false })
/** What the last action of the team did. */
const said = ref(null)
/** What happened to the case that she was answering, when it is no longer here. */
const gone = ref('')
const notice = ref(null)
const cases = ref(null)
const rest = ref(null)
const others = ref(null)
let request = 0

const team = computed(() => Boolean(auth.isAdmin && store.workspace?.is_admin))
const reveal = computed(() => (props.personal ? props.api.reveal : null))
const joined = computed(() => store.stages.filter(stage => stage.from_discovery))
const byHand = computed(() => store.stages.filter(stage => !stage.from_discovery))
const undelivered = computed(() => store.workspace?.undelivered || [])
/** A project without anything from a discovery keeps the page it had. */
const asBefore = computed(() => !joined.value.length && !undelivered.value.length && (team.value || byHand.value.length > 0))
const wanted = computed(() => props.focus || outline.value?.requirements.find(row => row.delivery?.requirement_id === props.place)?.key || '')
/** A link to a case that nobody published says the same as one to a case that never existed. */
const missing = computed(() => Boolean((props.focus || props.place) && !outline.value?.requirements.some(row => row.key === wanted.value)))
const aboutCase = computed(() => (state.value !== 'ready' ? '' : gone.value || (missing.value && outline.value.count ? t('platformDelivery.cases.unavailable') : '')))
const toAnswer = computed(() => byHand.value.flatMap(stage => stage.requirements).filter(row => row.review_status === 'in_review').length)
/** What was written about a whole stage is read below, where it is folded. */
const written = computed(() => joined.value.reduce((total, stage) => total + (stage.messages?.length || 0), 0))
/** He signs in the portal before anything else. */
const unsigned = computed(() => (team.value ? null : store.contracts.find(contract => contract.document_uuid && !['portal', 'external'].includes(contract.signature_status))))

async function readCases() {
  outline.value = await props.api.read()
}
/** After something happened to the case that she was answering. If it is no longer here, the page says what it was. */
async function readAgain(key, message) {
  await readCases()
  const here = outline.value.requirements.some(row => row.key === key)
  gone.value = here ? '' : message
  return here
}
/** Whoever asked for another page is neither brought back nor moved there: a slow reading can end after they left. */
let left = false
const leave = () => { left = true }
onBeforeRouteLeave(leave)
onBeforeUnmount(leave)

const PAGE_IN = { es: 'es-co', en: 'en-us' }
/**
 * A case has one text, the one that the client approves, so the page is read in its language: with the address of the
 * other one it goes to the same place in this one. With cases in both, it stays. It never leaves a step behind to go back to.
 */
async function followLanguage({ phases }) {
  const [language, another] = new Set(phases.map(phase => phase.language))
  const page = another ? '' : PAGE_IN[language]
  if (left || !page || page === locale.value) return false
  await navigateTo(switchLocalePath(page), { replace: true })
  return true
}
async function load() {
  const current = ++request
  state.value = 'loading'
  said.value = null
  gone.value = ''
  try {
    const [workspace] = await Promise.all([store.fetchDelivery(props.projectId), readCases()])
    if (current !== request) return
    // Before any case is drawn: none is ever seen among texts of the other language.
    if (await followLanguage(outline.value)) return
    state.value = workspace.success ? 'ready' : 'failed'
  } catch {
    if (current === request) state.value = 'failed'
    return
  }
  await nextTick()
  // The link of an email names the stage: he goes to its next case or, if it was written by hand, to where it is folded.
  if (!props.stage || wanted.value || asBefore.value) return
  if (byHand.value.some(stage => stage.id === props.stage)) await showByHand(props.stage)
  else await cases.value?.goNext({ stage: props.stage })
}
async function showByHand(stage) {
  open.value.others = true
  await nextTick()
  document.getElementById(`stage-${stage}`)?.scrollIntoView({ block: 'start' })
}
function settle(answered) {
  gone.value = ''
  for (const item of answered) {
    const row = outline.value.requirements.find(({ delivery }) => delivery?.requirement_id === item.requirement_id)
    if (row) row.delivery = { ...row.delivery, ...item }
  }
}
async function sign() {
  open.value.rest = true
  await nextTick()
  rest.value?.sign(unsigned.value)
}
watch(() => [props.projectId, props.api], load, { immediate: true })
// Above all on a phone, she is looking at another part of the page.
watch(aboutCase, () => bringIntoView(notice.value?.$el), { flush: 'post' })
// What the team does to a delivery moves its cases, and they are read again. The first ones can come in the other language.
watch(() => store.version, async (now, before) => {
  if (!team.value || state.value !== 'ready' || now === before) return
  try {
    const moved = await props.api.read()
    if (!await followLanguage(moved)) outline.value = moved
  } catch { /* The ones on the page stay. */ }
})
</script>

<template>
  <DeliveryWorkspace v-if="state === 'ready' && asBefore" :project-id="projectId" loaded />
  <section v-else class="project-deliveries min-w-0 space-y-6" aria-labelledby="project-deliveries-title" data-testid="project-deliveries">
    <header class="space-y-1">
      <h2 id="project-deliveries-title" class="text-xl font-semibold text-text-default">{{ t('platformDelivery.navigation') }}</h2>
      <p v-if="team || outline?.count" class="text-sm text-text-muted">{{ t(team ? 'platformDelivery.cases.introTeam' : 'platformDelivery.cases.intro') }}</p>
    </header>
    <div v-if="state === 'loading'" role="status" class="space-y-3">
      <span class="sr-only">{{ t('platformDelivery.loading') }}</span>
      <BaseSkeleton v-for="line in 4" :key="line" variant="card" />
    </div>
    <BaseAlert v-else-if="state === 'failed'" variant="danger" role="alert">
      <p>{{ store.error || t('platformDelivery.loadError') }}</p>
      <BaseButton variant="secondary" size="sm" class="mt-3" @click="load">{{ t('platformDelivery.retry') }}</BaseButton>
    </BaseAlert>
    <template v-else>
      <BaseAlert v-if="said && !store.hasConflict" :variant="said.tone" role="status" data-testid="delivery-said">{{ said.message }}</BaseAlert>
      <BaseAlert v-if="store.hasConflict" variant="warning" role="alert" data-testid="delivery-conflict">
        <p>{{ t('platformDelivery.conflict') }}</p>
        <BaseButton variant="secondary" size="sm" class="mt-3" @click="load">{{ t('platformDelivery.refresh') }}</BaseButton>
      </BaseAlert>
      <BaseAlert v-if="unsigned" variant="warning" :title="t('platformDelivery.cases.signFirst')" data-testid="delivery-sign-first">
        <p>{{ t('platformDelivery.cases.signFirstHint', { title: unsigned.title }) }}</p>
        <BaseButton size="sm" class="mt-3" @click="sign">{{ t('platformDelivery.sign') }}</BaseButton>
      </BaseAlert>
      <DeliveryStages v-if="team" :stages="joined" :undelivered="undelivered" :busy="store.isUpdating" @prepare="rest?.prepare()" @publish="rest?.publish($event)" @copy="rest?.copy($event)" />
      <BaseAlert v-if="aboutCase" ref="notice" variant="info" role="status" tabindex="-1" class="scroll-mt-32" data-testid="delivery-case-unavailable">{{ aboutCase }}</BaseAlert>
      <DeliveryCases v-if="outline.count" ref="cases" :outline="outline" :project-id="projectId" :team="team" :reveal="reveal" :focus="wanted" :link-of="linkOf" :report-of="reportOf"
        :reload="readAgain" @answered="settle" @historical="rest?.historical($event)" @leave="emit('leave', $event)" />
      <BaseEmptyState v-else-if="!team" :title="t('platformDelivery.cases.nothing')" :description="t('platformDelivery.cases.nothingHint')" data-testid="delivery-nothing" />

      <section v-if="byHand.length" class="min-w-0 border-t border-border-default pt-4">
        <h3><BaseButton unstyled type="button" class="flex min-h-11 w-full items-center gap-2 text-left text-base font-semibold text-text-default" :aria-expanded="open.others" :aria-controls="id + 'others'" data-testid="delivery-others-toggle" @click="open.others = !open.others">
          <ChevronRightIcon class="h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': open.others }" aria-hidden="true" />
          <span>{{ t('platformDelivery.cases.others') }}</span>{{ ' ' }}<span v-if="toAnswer && !team" class="text-sm font-normal text-text-muted">· {{ t('platformDelivery.cases.othersWaiting', { n: toAnswer }, toAnswer) }}</span>
        </BaseButton></h3>
        <BaseCollapse :id="id + 'others'" :open="open.others"><div v-if="open.others" class="pt-3"><DeliveryWorkspace ref="others" :project-id="projectId" part="others" loaded /></div></BaseCollapse>
      </section>
      <section v-if="store.contracts.length || team" class="min-w-0 border-t border-border-default pt-4">
        <h3><BaseButton unstyled type="button" class="flex min-h-11 w-full items-center gap-2 text-left text-base font-semibold text-text-default" :aria-expanded="open.rest" :aria-controls="id + 'rest'" data-testid="delivery-rest-toggle" @click="open.rest = !open.rest">
          <ChevronRightIcon class="h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': open.rest }" aria-hidden="true" />
          <span>{{ t('platformDelivery.cases.rest') }}</span>{{ ' ' }}<span v-if="written" class="text-sm font-normal text-text-muted">· {{ t('platformDelivery.cases.restMessages', { n: written }, written) }}</span>
        </BaseButton></h3>
        <!-- Its windows also serve the buttons above, so it is always there. -->
        <BaseCollapse :id="id + 'rest'" :open="open.rest"><div class="pt-3"><DeliveryWorkspace ref="rest" :project-id="projectId" part="rest" loaded :shown="open.rest" @say="said = $event" /></div></BaseCollapse>
      </section>
    </template>
  </section>
</template>

<style>
/* In the dark the brand colour is the one of the cards: the chosen answer and what somebody quotes would lose their edge. */
.dark .project-deliveries { --color-primary-rgb: var(--color-text-brand-rgb); }
</style>
