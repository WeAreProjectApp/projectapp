<script setup>
/** One requirement: closed it is a title with its state, open it is each part in its own block and always in the same order. */
import { computed, reactive, useId } from 'vue'
import { ChevronRightIcon } from '@heroicons/vue/24/outline'
import BaseBadge from '~/components/base/BaseBadge.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import { inheritedLevels, localName, usedGroups } from '~/utils/requirementOutline'
import RequirementBody from './RequirementBody.vue'
import RequirementCopy from './RequirementCopy.vue'
import RequirementNews from './RequirementNews.vue'
import RequirementState from './RequirementState.vue'
import RequirementTestData from './RequirementTestData.vue'

const props = defineProps({
  requirement: { type: Object, required: true },
  outline: { type: Object, required: true },
  open: Boolean,
  phase: { type: String, default: '' },
  reveal: { type: Function, default: null },
  /** Address of this requirement, when the page can be shared. */
  link: { type: String, default: '' },
  /** Explain the parts where somebody can get lost. */
  help: Boolean,
  /** Whoever reads it is the team, which sees the state from the other side. */
  team: Boolean,
})
const emit = defineEmits(['toggle'])
const { t, locale } = useI18n()
const id = useId()
const shown = reactive({})
const place = computed(() => props.requirement.delivery || null)
const levels = computed(() => inheritedLevels(props.requirement, props.outline.dimensions, props.outline.general))
const others = computed(() => levels.value.reduce((total, level) => total + level.entries.length, 0))
const used = computed(() => usedGroups(props.requirement, props.outline.dimensions))
const nameOf = level => (level.node ? localName(level.node, locale.value) : '')
const titleOf = level => (level.node ? t('requirementOutline.data.from', { name: nameOf(level) }) : t('requirementOutline.data.general'))
/** For whom each datum works, in words: everything, a whole category, one group or only this requirement. */
const reachOf = (level) => {
  if (!level.node) return t('requirementOutline.data.servesAll')
  if (level.whole) return t('requirementOutline.data.servesCategory', { name: nameOf(level) })
  return level.count ? t('requirementOutline.data.servesGroup', { n: level.count }, level.count) : ''
}
/** The team sees a datum of an internal category here, and the client of the case does not. */
const hiddenText = group => (group.hiddenIn ? t('requirementOutline.data.hidden', { name: localName(group.hiddenIn, locale.value) }) : '')
</script>

<template>
  <article class="min-w-0 rounded-xl border border-border-default bg-surface" :data-requirement="requirement.key" :data-tour="open ? 'delivery-case' : undefined">
    <div class="flex min-w-0 items-start">
      <h5 class="min-w-0 flex-1">
        <!-- The margin leaves the title of a shared link below the bars that stay on top. -->
        <BaseButton unstyled type="button" class="flex min-h-11 w-full min-w-0 scroll-mt-32 items-start gap-3 rounded-xl px-3 py-3 text-left hover:bg-surface-raised sm:px-4"
          :aria-expanded="open" :aria-controls="id" data-testid="requirement-toggle" @click="emit('toggle')">
          <ChevronRightIcon class="mt-1 h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': open }" aria-hidden="true" />
          <span class="flex min-w-0 flex-1 flex-col gap-1.5 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between sm:gap-x-4">
            <span class="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3 sm:basis-60">
              <span class="min-w-0 font-medium leading-6 [overflow-wrap:anywhere]">{{ requirement.title }}</span>{{ ' ' }}
              <span class="shrink-0 text-xs font-semibold text-text-muted">{{ requirement.id }}</span>
            </span>{{ ' ' }}
            <RequirementState v-if="place" :status="place.status" :team="team" class="sm:pt-0.5" />
          </span>{{ ' ' }}
          <BaseBadge v-if="phase" class="mt-0.5 shrink-0">{{ phase }}</BaseBadge>
        </BaseButton>
      </h5>
      <span v-if="open && link" class="shrink-0 py-2 pr-2"><RequirementCopy :text="link" kind="case" /></span>
    </div>
    <BaseCollapse :id="id" :open="open">
      <div v-if="open" class="max-w-[72ch] space-y-6 px-4 pb-5 pt-2 text-sm leading-relaxed sm:pl-11" data-testid="requirement-body">
        <slot name="tools" />
        <RequirementNews v-if="place" :place="place" :team="team" />
        <RequirementBody :content="requirement" :help="help" />

        <section v-if="requirement.test_data.length || used.length" class="space-y-3" data-tour="delivery-case-data">
          <div class="flex items-center gap-1">
            <h6 class="font-semibold">{{ t('requirementOutline.data.forCase') }}</h6>
            <PlatformHint v-if="help" :about="t('requirementOutline.data.forCase')" :text="t('requirementOutline.help.forCase')" />
          </div>
          <RequirementTestData v-if="requirement.test_data.length" :title="t('requirementOutline.data.own')"
            :entries="requirement.test_data" :level="6" :reveal="reveal" data-testid="requirement-own-data">
            <template #actions><slot name="data-actions" /></template>
          </RequirementTestData>
          <RequirementTestData v-for="group in used" :key="group.id" :title="titleOf(group)" :entries="group.entries" :level="6"
            :reveal="reveal" :note="group.hiddenIn ? '' : reachOf(group)" :warning="hiddenText(group)" data-testid="requirement-used-data">
            <template #actions><slot name="used-actions" /></template>
          </RequirementTestData>
        </section>
        <slot v-if="!requirement.test_data.length" name="empty-data" />
        <slot v-if="!used.length" name="empty-used" />

        <section v-if="levels.length" class="space-y-3" data-testid="requirement-inherited">
          <div class="flex items-center gap-1">
            <h6>
              <BaseButton unstyled type="button" class="inline-flex min-h-8 items-center gap-2 text-left font-semibold"
                :aria-expanded="Boolean(shown.others)" :aria-controls="id + 'others'" @click="shown.others = !shown.others">
                <ChevronRightIcon class="h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': shown.others }" aria-hidden="true" />
                <span>{{ t('requirementOutline.data.inherited') }} <span class="font-normal text-text-muted">· {{ others }}</span></span>
              </BaseButton>
            </h6>
            <PlatformHint v-if="help" :about="t('requirementOutline.data.inherited')" :text="t('requirementOutline.help.inherited')" />
          </div>
          <BaseCollapse :id="id + 'others'" :open="Boolean(shown.others)">
            <div v-if="shown.others" class="space-y-3">
              <RequirementTestData v-for="level in levels" :key="level.id" :title="titleOf(level)" :entries="level.entries" :level="6"
                :reveal="reveal" :note="reachOf(level)" :overridden="requirement.overridden" />
            </div>
          </BaseCollapse>
        </section>

        <slot name="answer" />
        <slot name="team" />
      </div>
    </BaseCollapse>
  </article>
</template>
