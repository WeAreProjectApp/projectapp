<script setup>
/** One requirement: closed it is a title, open it is each part in its own block. */
import { computed, reactive, useId } from 'vue'
import { ChevronRightIcon } from '@heroicons/vue/24/outline'
import BaseBadge from '~/components/base/BaseBadge.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import { inheritedLevels, localName, usedGroups } from '~/utils/requirementOutline'
import RequirementCopy from './RequirementCopy.vue'
import RequirementTestData from './RequirementTestData.vue'
import RequirementText from './RequirementText.vue'

const props = defineProps({
  requirement: { type: Object, required: true },
  outline: { type: Object, required: true },
  open: Boolean,
  phase: { type: String, default: '' },
  reveal: { type: Function, default: null },
  /** Address of this requirement, when the page can be shared. */
  link: { type: String, default: '' },
  /** Address to report a problem with this requirement, already named. */
  report: { type: String, default: '' },
  /** Explain the parts where somebody can get lost. */
  help: Boolean,
})
const emit = defineEmits(['toggle', 'leave'])
const { t, locale } = useI18n()
const id = useId()
const shown = reactive({})
const flows = computed(() => props.requirement.workflows.filter(flow => flow.trigger || flow.note || flow.steps.length))
const levels = computed(() => inheritedLevels(props.requirement, props.outline.dimensions, props.outline.general))
const used = computed(() => usedGroups(props.requirement, props.outline.dimensions))
const usedNote = (group) => {
  if (!group.node) return t('requirementOutline.data.servesAll')
  if (group.whole) return t('requirementOutline.data.servesCategory', { name: localName(group.node, locale.value) })
  return group.count ? t('requirementOutline.data.servesGroup', { n: group.count }, group.count) : ''
}
const lineOf = level => t(level.node ? 'requirementOutline.data.levelLine' : 'requirementOutline.data.generalLine',
  { n: level.entries.length, name: level.node ? localName(level.node, locale.value) : '' }, level.entries.length)
const titleOf = level => (level.node
  ? t('requirementOutline.data.of', { name: localName(level.node, locale.value) }) : t('requirementOutline.data.general'))
</script>

<template>
  <article class="min-w-0 rounded-xl border border-border-default bg-surface" :data-requirement="requirement.key">
    <div class="flex min-w-0 items-start">
      <h5 class="min-w-0 flex-1">
        <!-- The margin leaves the title of a shared link below the bars that stay on top. -->
        <BaseButton unstyled type="button" class="flex min-h-11 w-full min-w-0 scroll-mt-32 items-start gap-3 rounded-xl px-3 py-3 text-left hover:bg-surface-raised sm:px-4"
          :aria-expanded="open" :aria-controls="id" data-testid="requirement-toggle" @click="emit('toggle')">
          <ChevronRightIcon class="mt-1 h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': open }" aria-hidden="true" />
          <span class="flex min-w-0 flex-1 flex-col gap-0.5 sm:flex-row sm:gap-3">
            <span class="shrink-0 text-xs font-semibold leading-6 text-text-brand">{{ requirement.id }}</span>{{ ' ' }}
            <span class="min-w-0 font-medium leading-6 [overflow-wrap:anywhere]">{{ requirement.title }}</span>
          </span>{{ ' ' }}
          <BaseBadge v-if="phase" class="mt-0.5 shrink-0">{{ phase }}</BaseBadge>
        </BaseButton>
      </h5>
      <span v-if="open && link" class="shrink-0 py-2 pr-2"><RequirementCopy :text="link" kind="case" /></span>
    </div>
    <BaseCollapse :id="id" :open="open">
      <div v-if="open" class="max-w-[72ch] space-y-6 px-4 pb-5 pt-2 text-sm leading-relaxed sm:pl-11" data-testid="requirement-body">
        <slot name="tools" />
        <section v-if="requirement.description" class="space-y-1.5">
          <h6 class="font-semibold">{{ t('requirementOutline.description') }}</h6>
          <RequirementText :source="requirement.description" />
        </section>

        <section v-if="requirement.roles.length" class="space-y-3">
          <h6 class="font-semibold">{{ t('requirementOutline.roles') }}</h6>
          <div v-for="(role, index) in requirement.roles" :key="index" class="space-y-2 border-l-2 border-border-default pl-3">
            <p class="font-semibold text-text-brand">{{ role.name }}</p>
            <div v-if="role.actions" class="space-y-1">
              <p class="text-text-muted">{{ t('requirementOutline.can') }}</p>
              <RequirementText :source="role.actions" />
            </div>
            <div v-if="role.visibility" class="space-y-1">
              <p class="text-text-muted">{{ t('requirementOutline.sees') }}</p>
              <RequirementText :source="role.visibility" />
            </div>
          </div>
        </section>

        <section v-for="(flow, index) in flows" :key="index" class="space-y-2">
          <h6 class="font-semibold">{{ t('requirementOutline.workflow') }}</h6>
          <div v-if="flow.trigger" class="space-y-1">
            <p class="text-text-muted">{{ t('requirementOutline.startsWhen') }}</p>
            <RequirementText :source="flow.trigger" />
          </div>
          <RequirementText v-if="flow.note" :source="flow.note" />
          <ol v-if="flow.steps.length" class="list-decimal space-y-2 pl-6 marker:font-bold marker:text-text-brand">
            <li v-for="(step, position) in flow.steps" :key="position" class="pl-1"><RequirementText :source="step" /></li>
          </ol>
        </section>

        <blockquote v-if="requirement.expected_result" class="space-y-1.5 rounded-r-xl border-l-4 border-success-strong bg-success-soft px-4 py-3" data-testid="requirement-expected">
          <div class="flex items-center gap-1">
            <h6 class="font-semibold">{{ t('requirementOutline.expected') }}</h6>
            <PlatformHint v-if="help" :about="t('requirementOutline.expected')" :text="t('requirementOutline.help.expected')" />
          </div>
          <RequirementText :source="requirement.expected_result" />
        </blockquote>

        <RequirementTestData v-if="requirement.test_data.length" :title="t('requirementOutline.data.own')"
          :entries="requirement.test_data" :level="6" :reveal="reveal" data-testid="requirement-own-data">
          <template #actions><slot name="data-actions" /></template>
        </RequirementTestData>
        <slot v-else name="empty-data" />
        <RequirementTestData v-for="group in used" :key="group.id" :title="titleOf(group)" :entries="group.entries" :level="6"
          :reveal="reveal" data-testid="requirement-used-data">
          <template #actions><slot name="used-actions" /></template>
          <template v-if="usedNote(group)" #note><p class="pt-1 text-text-muted">{{ usedNote(group) }}</p></template>
        </RequirementTestData>
        <slot v-if="!used.length" name="empty-used" />

        <section v-if="levels.length" class="space-y-2" data-testid="requirement-inherited">
          <div class="flex items-center gap-1">
            <h6 class="font-semibold">{{ t('requirementOutline.data.inherited') }}</h6>
            <PlatformHint v-if="help" :about="t('requirementOutline.data.inherited')" :text="t('requirementOutline.help.inherited')" />
          </div>
          <div v-for="level in levels" :key="level.id" class="space-y-2">
            <BaseButton unstyled type="button" class="inline-flex min-h-8 items-center gap-2 text-left text-text-brand underline-offset-2 hover:underline"
              :aria-expanded="Boolean(shown[level.id])" :aria-controls="id + level.id" @click="shown[level.id] = !shown[level.id]">
              <ChevronRightIcon class="h-4 w-4 shrink-0 motion-safe:transition-transform" :class="{ 'rotate-90': shown[level.id] }" aria-hidden="true" />
              {{ lineOf(level) }}
            </BaseButton>
            <div :id="id + level.id">
              <RequirementTestData v-if="shown[level.id]" :title="titleOf(level)" :entries="level.entries" :level="6"
                :reveal="reveal" :overridden="requirement.overridden" force-open />
            </div>
          </div>
        </section>

        <div v-if="report" class="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-border-default pt-4">
          <p class="text-text-muted">{{ t('requirementOutline.report.question') }}</p>
          <BaseButton as="NuxtLink" :to="report" variant="secondary" size="sm" data-testid="requirement-report" @click="emit('leave')">{{ t('requirementOutline.report.action') }}</BaseButton>
        </div>
        <slot name="team" />
      </div>
    </BaseCollapse>
  </article>
</template>
