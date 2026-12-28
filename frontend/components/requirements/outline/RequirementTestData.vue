<script setup>
/** One box of test data: each group apart, each name above its values. */
import { computed, ref, useId } from 'vue'
import { ChevronDownIcon, ClipboardDocumentListIcon } from '@heroicons/vue/24/outline'
import BaseBadge from '~/components/base/BaseBadge.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import { dataGroups, FOLD_AFTER, isPasswordName } from '~/utils/requirementOutline'
import RequirementSecret from './RequirementSecret.vue'
import RequirementText from './RequirementText.vue'

const props = defineProps({
  title: { type: String, required: true },
  entries: { type: Array, required: true },
  /** Heading level inside the page: the general box is an h3 and the one of a requirement an h6. */
  level: { type: Number, default: 5 },
  reveal: { type: Function, default: null },
  /** Data that the requirement replaces with its own. */
  overridden: { type: Array, default: () => [] },
  forceOpen: Boolean,
  /** What these data are for, when the page explains itself. */
  help: { type: String, default: '' },
  /** For which requirements they work, in words. */
  note: { type: String, default: '' },
  /** What nobody should miss about them, such as that the client does not see them. */
  warning: { type: String, default: '' },
  /** A box with more data than these starts folded. */
  foldAfter: { type: Number, default: FOLD_AFTER },
})
const { t } = useI18n()
const id = useId()
const chosen = ref(null)
const foldable = computed(() => props.entries.length > props.foldAfter)
const open = computed(() => !foldable.value || (chosen.value ?? props.forceOpen))
const groups = computed(() => dataGroups(props.entries))
const copyable = label => (label && !isPasswordName(label) ? 'all' : 'targets')
</script>

<template>
  <section class="min-w-0 rounded-xl border border-border-default bg-surface-raised p-3 text-sm sm:p-4" data-testid="requirement-test-data">
    <header class="flex min-w-0 flex-wrap items-center gap-2">
      <div class="flex min-w-0 flex-1 items-center gap-1">
        <component :is="'h' + level" class="min-w-0 font-semibold [overflow-wrap:anywhere]" :class="{ 'flex-1': foldable }">
          <BaseButton v-if="foldable" unstyled type="button" class="flex w-full items-center gap-2 text-left"
            :aria-expanded="open" :aria-controls="id" data-testid="requirement-data-toggle" @click="chosen = !open">
            <ClipboardDocumentListIcon class="h-4 w-4 shrink-0 text-text-default" aria-hidden="true" />
            <span class="min-w-0">{{ title }} <span class="font-normal text-text-muted">· {{ entries.length }}</span></span>
            <ChevronDownIcon class="ml-auto h-4 w-4 shrink-0 motion-safe:transition-transform" :class="{ 'rotate-180': open }" aria-hidden="true" />
          </BaseButton>
          <span v-else class="flex items-center gap-2">
            <ClipboardDocumentListIcon class="h-4 w-4 shrink-0 text-text-default" aria-hidden="true" />
            <span class="min-w-0">{{ title }} <span class="font-normal text-text-muted">· {{ entries.length }}</span></span>
          </span>
        </component>
        <PlatformHint v-if="help" :about="title" :text="help" />
      </div>
      <slot name="actions" />
    </header>
    <p v-if="note" class="pt-1 text-text-muted" data-testid="requirement-data-note">{{ note }}</p>
    <p v-if="warning" class="pt-2" data-testid="requirement-data-warning"><BaseBadge variant="warning" textPolicy="wrap">{{ warning }}</BaseBadge></p>
    <BaseCollapse :id="id" :open="open">
      <div v-if="open" class="divide-y divide-border-default pt-3">
        <dl v-for="group in groups" :key="group.group" class="space-y-3 py-3 first:pt-0 last:pb-0" data-testid="requirement-data-group">
          <div v-for="row in group.rows" :key="row.entries[0].id" class="min-w-0">
            <dt v-if="row.label" class="font-semibold [overflow-wrap:anywhere]">{{ row.label }}</dt>
            <dd v-for="(entry, index) in row.entries" :key="entry.id" class="min-w-0 space-y-1 py-0.5" :data-entry="entry.id"
              :class="{ 'mt-2 border-t border-border-muted pt-2.5': index }">
              <RequirementText v-if="entry.value" :source="entry.value" :copyable="copyable(entry.label)" />
              <RequirementSecret v-if="entry.has_password" :id="entry.id" :reveal="reveal" />
              <p v-if="overridden.includes(entry.id)" class="text-xs text-text-muted">{{ t('requirementOutline.data.overridden') }}</p>
            </dd>
          </div>
        </dl>
      </div>
    </BaseCollapse>
  </section>
</template>
