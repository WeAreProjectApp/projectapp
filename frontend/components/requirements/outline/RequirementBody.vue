<script setup>
/**
 * What a requirement says, always in the same order. A text that is no longer in force is read alike, without its marks.
 *
 * Nothing here takes the colour of the brand: each account can choose its own, and with some of them the numbers of the
 * steps ended up white on white.
 */
import { computed, ref, useId } from 'vue'
import { ChevronRightIcon } from '@heroicons/vue/24/outline'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import RequirementText from './RequirementText.vue'

const props = defineProps({
  /** { description, roles, workflows, expected_result } */
  content: { type: Object, required: true },
  help: Boolean,
  /** It is not in force any more: nothing in it calls for attention. */
  quiet: Boolean,
})
const { t } = useI18n()
const id = useId()
const rolesOpen = ref(false)
const flows = computed(() => props.content.workflows.filter(flow => flow.trigger || flow.note || flow.steps.length))
const names = computed(() => props.content.roles.map(role => role.name).filter(Boolean).join(', '))
const detailed = computed(() => props.content.roles.some(role => role.actions || role.visibility))
</script>

<template>
  <div class="min-w-0 space-y-6">
    <section v-if="content.description || content.roles.length" class="space-y-3">
      <div v-if="content.description" class="space-y-1.5">
        <h6 class="font-semibold">{{ t('requirementOutline.description') }}</h6>
        <RequirementText :source="content.description" />
      </div>
      <div v-if="content.roles.length" data-testid="requirement-roles">
        <BaseButton v-if="detailed" unstyled type="button" class="inline-flex min-h-8 items-start gap-2 text-left" :aria-expanded="rolesOpen" :aria-controls="id" @click="rolesOpen = !rolesOpen">
          <ChevronRightIcon class="mt-1 h-4 w-4 shrink-0 text-text-muted motion-safe:transition-transform" :class="{ 'rotate-90': rolesOpen }" aria-hidden="true" />
          <span class="min-w-0 [overflow-wrap:anywhere]"><strong class="font-semibold">{{ t('requirementOutline.whoDoesIt') }}:</strong> {{ names || t('requirementOutline.unnamedRole') }}</span>
        </BaseButton>
        <p v-else class="[overflow-wrap:anywhere]"><strong class="font-semibold">{{ t('requirementOutline.whoDoesIt') }}:</strong> {{ names }}</p>
        <BaseCollapse v-if="detailed" :id="id" :open="rolesOpen">
          <div v-if="rolesOpen" class="space-y-3 pt-2 sm:pl-6">
            <div v-for="(role, index) in content.roles" :key="index" class="space-y-2 border-l-2 border-border-default pl-3">
              <p v-if="role.name" class="font-semibold">{{ role.name }}</p>
              <div v-if="role.actions" class="space-y-1">
                <p class="text-text-muted">{{ t('requirementOutline.can') }}</p>
                <RequirementText :source="role.actions" />
              </div>
              <div v-if="role.visibility" class="space-y-1">
                <p class="text-text-muted">{{ t('requirementOutline.sees') }}</p>
                <RequirementText :source="role.visibility" />
              </div>
            </div>
          </div>
        </BaseCollapse>
      </div>
    </section>

    <section v-for="(flow, index) in flows" :key="index" class="space-y-2" data-testid="requirement-steps">
      <h6 class="font-semibold">{{ t('requirementOutline.steps') }}</h6>
      <p v-if="flow.trigger" class="text-text-muted">{{ t('requirementOutline.startsWhen') }}</p>
      <RequirementText v-if="flow.trigger" :source="flow.trigger" />
      <RequirementText v-if="flow.note" :source="flow.note" />
      <!-- The number is bold and a little larger than its step, so that a list is seen before reading it. -->
      <ol v-if="flow.steps.length" class="list-decimal space-y-2.5 pl-8 marker:text-base marker:font-bold marker:text-text-default">
        <li v-for="(step, position) in flow.steps" :key="position" class="pl-1"><RequirementText :source="step" /></li>
      </ol>
    </section>

    <blockquote v-if="content.expected_result" class="space-y-1.5 border-l-4 px-4" :class="quiet ? 'border-text-subtle/50' : 'rounded-r-xl border-success-strong bg-success-soft py-3'" data-testid="requirement-expected">
      <div class="flex items-center gap-1">
        <h6 class="font-semibold">{{ t('requirementOutline.expected') }}</h6>
        <PlatformHint v-if="help" :about="t('requirementOutline.expected')" :text="t('requirementOutline.help.expected')" />
      </div>
      <RequirementText :source="content.expected_result" />
    </blockquote>
  </div>
</template>
