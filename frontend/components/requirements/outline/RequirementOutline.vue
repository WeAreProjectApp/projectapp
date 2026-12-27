<script setup>
/**
 * The discovery in reading order: general data, one category at a time, its
 * subcategories with their data, and in each of them its requirements.
 * Panel and Platform show it with this same component.
 */
import { computed, nextTick, onBeforeUnmount, reactive, ref, useId, watch } from 'vue'
import { ChevronRightIcon } from '@heroicons/vue/24/outline'
import BaseBadge from '~/components/base/BaseBadge.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import BaseEmptyState from '~/components/base/BaseEmptyState.vue'
import BaseInput from '~/components/base/BaseInput.vue'
import BaseSelect from '~/components/base/BaseSelect.vue'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import { nextCase } from '~/utils/deliveryCases'
import { FOLD_AFTER, localName, placeOf, visibleDimension } from '~/utils/requirementOutline'
import RequirementCase from './RequirementCase.vue'
import RequirementState from './RequirementState.vue'
import RequirementTestData from './RequirementTestData.vue'

/** Requirements are drawn a few at a time so that «open all» never freezes the page. */
const AT_ONCE = 12

const props = defineProps({
  outline: { type: Object, required: true },
  /** Asks the server for one password by the id of its datum. */
  reveal: { type: Function, default: null },
  /** Requirement that a shared link asks for. */
  focus: { type: String, default: '' },
  linkOf: { type: Function, default: null },
  /** Help icons, for whoever reads it to test. The team works without them. */
  help: Boolean,
  /** Who tests or corrects it here: only the group of the next case that waits for him starts open. */
  turn: { type: String, default: '' },
  /** Whoever reads it is the team, which sees the states from the other side. */
  team: Boolean,
})
const { t, locale } = useI18n()
const id = useId()
const axisKey = ref(null)
const phase = ref('')
const search = ref('')
const query = ref('')
const closedNodes = reactive({})
const openCases = reactive({})
const root = ref(null)
let typing
let drawing
let foundCases = []

const dimensions = computed(() => props.outline.dimensions)
const axisOptions = computed(() => dimensions.value.filter(axis => axis.key).map(axis => ({
  value: axis.key, label: localName(axis, locale.value),
})))
const phases = computed(() => props.outline.phases)
const phaseLabel = proposalId => {
  const found = phases.value.length > 1 && phases.value.find(item => item.proposal_id === proposalId)
  return found ? t('requirementOutline.phaseShort', { n: found.order }) : ''
}
const phaseOptions = computed(() => [
  { value: '', label: t('requirementOutline.allPhases') },
  ...phases.value.map(item => ({ value: String(item.proposal_id), label: `${phaseLabel(item.proposal_id)} · ${item.title}` })),
])
const axis = computed(() => visibleDimension(props.outline, axisKey.value, { phase: Number(phase.value) || null, search: query.value }))
const helpOf = key => (props.help ? t('requirementOutline.help.' + key) : '')
/** Where somebody tests, the data of a group must not push its cases down. */
const foldAfter = computed(() => (props.turn ? 3 : FOLD_AFTER))
const nameOf = node => (node.key ? localName(node, locale.value)
  : t(axis.value.key ? 'requirementOutline.uncategorized' : 'requirementOutline.allCases'))
const found = computed(() => axis.value && (axis.value.shown || axis.value.dataFound || axis.value.generalFound || axis.value.nodes.length))
const nodeId = node => `${axis.value.key ?? '-'}/${node.key ?? '-'}`
/** Decided once for each category: a group must not close by itself when its case is answered. */
const starts = {}
function startsOpen(node) {
  if (!props.turn) return true
  starts[axis.value.key] ??= nextCase(props.outline, axis.value, { turn: props.turn }) || axis.value.subcategories[0]?.requirements[0] || ''
  return axis.value.subcategories.find(({ key }) => key === node.key)?.requirements.includes(starts[axis.value.key]) ?? false
}
const nodeOpen = node => !(closedNodes[nodeId(node)] ?? !startsOpen(node))
const approvedIn = node => [...node.requirements, ...node.references].filter(row => row.delivery?.status === 'approved').length
const countOf = node => [t('requirementOutline.results', { n: node.shown }, node.shown),
  props.turn && node.shown && t('requirementOutline.approvedCount', { n: approvedIn(node) }, approvedIn(node))].filter(Boolean).join(' · ')
const levelNote = node => (node ? t('requirementOutline.data.worksForGroup', { n: node.count, name: nameOf(node) }, node.count) : t('requirementOutline.data.worksForCategory'))
/** The same requirement can be read whole in one place and as a reference in another. */
const caseId = (node, row, reference) => `${nodeId(node)}/${row.key}${reference ? '/ref' : ''}`

/** Only where each requirement is whole: opening its references would repeat it. */
const visibleCases = () => axis.value.nodes.flatMap(node => node.requirements.map(row => caseId(node, row)))
function draw(pending) {
  clearTimeout(drawing)
  pending.splice(0, AT_ONCE).forEach(key => { openCases[key] = true })
  if (pending.length) drawing = setTimeout(() => draw(pending), 30)
}
function openAll() {
  axis.value.nodes.forEach(node => { closedNodes[nodeId(node)] = false })
  draw(visibleCases())
}
function close(keys) {
  clearTimeout(drawing)
  keys.forEach(key => { openCases[key] = false })
}
const closeAll = () => close(Object.keys(openCases))

/** What matches opens, and closes again when the search changes. */
function applySearch(text) {
  close(foundCases)
  query.value = text
  foundCases = text.length > 1 ? visibleCases().filter(key => !openCases[key]) : []
  if (foundCases.length) openAll()
}

/** The title of a case is also the button that opens it. */
const titleOf = (place, key) => root.value?.querySelector(`[data-node="${nodeId(place)}"] [data-requirement="${key}"] button`)

/** Leaves the keyboard on a case and nothing else changes. */
function focusOn(key) {
  const place = placeOf(axis.value, key)
  if (place) titleOf(place, key)?.focus()
}

async function goTo(key) {
  phase.value = search.value = query.value = ''
  const place = placeOf(axis.value, key)
  if (!place) return false
  closedNodes[nodeId(place)] = false
  openCases[caseId(place, { key })] = true
  await nextTick()
  // A page that arrives is drawn apart until the previous one has left: there, nothing scrolls or takes the focus.
  while (root.value?.isConnected === false) await new Promise(requestAnimationFrame)
  const title = titleOf(place, key)
  title?.scrollIntoView({ block: 'start' })
  title?.focus({ preventScroll: true })
  return true
}
/** Opens the next case that waits, in the order that is on the page. Without any, it says so. */
const goNext = (options = {}) => {
  const key = nextCase(props.outline, axis.value, { turn: props.turn, ...options })
  return key ? goTo(key) : Promise.resolve(false)
}

watch(search, value => {
  clearTimeout(typing)
  typing = setTimeout(() => applySearch(value.trim()), 250)
})
watch(() => props.focus, key => { if (key) nextTick(() => goTo(key)) }, { immediate: true })
onBeforeUnmount(() => { clearTimeout(typing); clearTimeout(drawing) })
defineExpose({ goTo, goNext, focusOn })
</script>

<template>
  <div ref="root" class="min-w-0 space-y-6 text-text-default" data-testid="requirement-outline">
    <RequirementTestData v-if="outline.general.length" :title="t('requirementOutline.data.general')" :entries="outline.general" :note="t('requirementOutline.data.worksForAll')"
      :level="3" :reveal="reveal" :help="helpOf('general')" :force-open="axis?.generalFound" data-testid="requirement-general-data" data-tour="delivery-general-data">
      <template #actions><slot name="level-actions" :target="{ general: true }" :entries="outline.general" :label="t('requirementOutline.data.generalName')" /></template>
    </RequirementTestData>
    <slot v-else name="empty-level" :target="{ general: true }" :label="t('requirementOutline.data.generalName')" />

    <div role="search" :aria-label="t('requirementOutline.toolbar')" class="flex min-w-0 flex-col gap-3 text-sm sm:flex-row sm:flex-wrap">
      <div v-if="axisOptions.length" class="min-w-0 space-y-1 sm:w-52" data-tour="delivery-group-by">
        <div class="flex items-center gap-1">
          <label :for="id + 'axis'" class="font-medium">{{ t('requirementOutline.groupBy') }}</label>
          <PlatformHint v-if="help" :about="t('requirementOutline.groupBy')" :text="helpOf('groupBy')" />
        </div>
        <BaseSelect :id="id + 'axis'" :model-value="axis?.key" :options="axisOptions" data-testid="requirement-group-by" @update:model-value="axisKey = $event" />
      </div>
      <label v-if="phases.length > 1" class="min-w-0 space-y-1 sm:w-52"><span class="font-medium">{{ t('requirementOutline.phase') }}</span>
        <BaseSelect v-model="phase" :options="phaseOptions" data-testid="requirement-phase" />
      </label>
      <label class="min-w-0 space-y-1 sm:min-w-64 sm:flex-1"><span class="font-medium">{{ t('requirementOutline.search') }}</span>
        <BaseInput v-model="search" type="search" :placeholder="t('requirementOutline.searchHint')" data-testid="requirement-search" />
      </label>
    </div>

    <BaseEmptyState v-if="!outline.count" :title="t('requirementOutline.empty')" />
    <template v-else-if="axis">
      <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-border-default pb-2">
        <div class="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
          <h3 class="min-w-0 text-base font-semibold [overflow-wrap:anywhere]">{{ axis.key ? localName(axis, locale) : t('requirementOutline.allCases') }}</h3>
          <p role="status" class="text-sm text-text-muted" data-testid="requirement-count">{{ t('requirementOutline.results', { n: axis.shown }, axis.shown) }}</p>
          <BaseBadge v-if="axis.client_visible === false" variant="warning" textPolicy="wrap">{{ t('requirementOutline.internal') }}</BaseBadge>
        </div>
        <div class="flex flex-wrap gap-2">
          <BaseButton size="sm" variant="secondary" data-testid="requirement-open-all" @click="openAll">{{ t('requirementOutline.openAll') }}</BaseButton>
          <BaseButton size="sm" variant="secondary" data-testid="requirement-close-all" @click="closeAll">{{ t('requirementOutline.closeAll') }}</BaseButton>
        </div>
      </div>
      <RequirementTestData v-if="axis.test_data.length" :title="t('requirementOutline.data.of', { name: localName(axis, locale) })"
        :entries="axis.test_data" :level="4" :reveal="reveal" :note="levelNote(null)" :fold-after="foldAfter" :force-open="axis.dataFound">
        <template #actions><slot name="level-actions" :target="{ category: axis.key }" :entries="axis.test_data" :label="localName(axis, locale)" /></template>
      </RequirementTestData>
      <slot v-else-if="axis.key" name="empty-level" :target="{ category: axis.key }" :label="localName(axis, locale)" />

      <p v-if="!found" role="status" class="text-sm text-text-muted">{{ t('requirementOutline.noResults') }}</p>
      <section v-for="node in axis.nodes" :key="nodeId(node)" class="min-w-0 space-y-3" :data-node="nodeId(node)">
        <h4 class="min-w-0">
          <BaseButton unstyled type="button" class="flex min-h-11 w-full min-w-0 items-center gap-2 rounded-lg py-2 text-left font-semibold"
            :aria-expanded="nodeOpen(node)" :aria-controls="id + nodeId(node)" data-testid="requirement-node-toggle" @click="closedNodes[nodeId(node)] = nodeOpen(node)">
            <ChevronRightIcon class="h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': nodeOpen(node) }" aria-hidden="true" />
            <span class="min-w-0 [overflow-wrap:anywhere]">{{ nameOf(node) }}</span>{{ ' ' }}
            <span class="ml-auto shrink-0 text-right text-sm font-normal text-text-muted" data-testid="requirement-node-count">{{ countOf(node) }}</span>
          </BaseButton>
        </h4>
        <BaseCollapse :id="id + nodeId(node)" :open="nodeOpen(node)">
          <div class="min-w-0 space-y-3 pb-3 sm:pl-6">
            <RequirementTestData v-if="node.test_data.length" :title="t('requirementOutline.data.of', { name: nameOf(node) })"
              :entries="node.test_data" :level="5" :reveal="reveal" :help="helpOf('level')" :note="node.key ? levelNote(node) : ''" :fold-after="foldAfter"
              :force-open="node.dataFound" data-tour="delivery-group-data">
              <template #actions><slot name="level-actions" :target="{ category: axis.key, subcategory: node.key }" :entries="node.test_data" :label="nameOf(node)" /></template>
            </RequirementTestData>
            <slot v-else-if="node.key" name="empty-level" :target="{ category: axis.key, subcategory: node.key }" :label="nameOf(node)" />
            <RequirementCase v-for="row in node.requirements" :key="row.key" :requirement="row" :outline="outline" :reveal="reveal"
              :phase="phaseLabel(row.proposal_id)" :link="linkOf ? linkOf(row.key) : ''" :help="help" :team="team"
              :open="Boolean(openCases[caseId(node, row)])" @toggle="openCases[caseId(node, row)] = !openCases[caseId(node, row)]">
              <template #tools><slot name="case-tools" :requirement="row" :siblings="node.requirements" /></template>
              <template #data-actions><slot name="case-actions" :requirement="row" /></template>
              <template #empty-data><slot name="empty-case" :requirement="row" /></template>
              <template #used-actions><slot name="used-actions" :requirement="row" /></template>
              <template #empty-used><slot name="empty-used" :requirement="row" /></template>
              <template #answer><slot name="case-answer" :requirement="row" /></template>
              <template #team><slot name="case-team" :requirement="row" /></template>
            </RequirementCase>
            <slot name="node-end" :category="axis" :node="node" />
            <template v-if="node.references.length">
              <div class="flex items-center gap-1 pt-2">
                <p class="text-sm font-medium text-text-muted">{{ t('requirementOutline.alsoHere') }}</p>
                <PlatformHint v-if="help" :about="t('requirementOutline.alsoHere')" :text="helpOf('alsoHere')" />
              </div>
              <ul v-if="turn" class="space-y-2">
                <!-- It is answered in one place only. Here it says how it is doing and takes there. -->
                <li v-for="row in node.references" :key="row.key" class="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-1.5 rounded-xl border border-dashed border-border-default bg-surface px-3 py-2.5 text-sm sm:px-4" :data-reference="row.key">
                  <BaseButton unstyled type="button" class="min-w-0 text-left text-text-brand underline-offset-2 hover:underline [overflow-wrap:anywhere]" @click="goTo(row.key)">
                    {{ row.title }} <span class="text-xs font-semibold text-text-muted">{{ row.id }}</span>
                  </BaseButton>
                  <span class="text-xs text-text-muted">{{ t('requirementOutline.wholeIn', { name: nameOf(placeOf(axis, row.key)) }) }}</span>
                  <RequirementState v-if="row.delivery" :status="row.delivery.status" :team="team" />
                </li>
              </ul>
              <template v-else>
                <RequirementCase v-for="row in node.references" :key="row.key" :requirement="row" :outline="outline" :reveal="reveal"
                  class="border-dashed" :phase="phaseLabel(row.proposal_id)" :help="help" :team="team"
                  :open="Boolean(openCases[caseId(node, row, true)])" @toggle="openCases[caseId(node, row, true)] = !openCases[caseId(node, row, true)]" />
              </template>
            </template>
          </div>
        </BaseCollapse>
      </section>
    </template>
  </div>
</template>
