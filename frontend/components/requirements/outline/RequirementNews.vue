<script setup>
/** What moved in a requirement since its last answer, before reading it again. The internal note of the team never comes here. */
import { computed, nextTick, ref, useId } from 'vue'
import { ArchiveBoxIcon, ChevronRightIcon } from '@heroicons/vue/24/outline'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import { formatDate, formatDayMonth } from '~/utils/formatDate'
import RequirementBody from './RequirementBody.vue'

const props = defineProps({
  place: { type: Object, required: true },
  team: Boolean,
})
const { t, locale } = useI18n()
const id = useId()
const open = ref(false)
const toggle = ref(null)
const language = computed(() => (locale.value.startsWith('en') ? 'en' : 'es'))
const day = value => formatDate(value, { locale: language.value })
const named = parts => new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(parts.map(part => t('requirementOutline.parts.' + part)))
/** Another version is in force: the approved one is kept, with its text. */
const before = computed(() => (props.place.approved?.content ? props.place.approved : null))
const rows = computed(() => {
  if (before.value) {
    return [
      before.value.parts.length && ['whatChanged', named(before.value.parts)],
      ['approvedBefore', day(before.value.at)],
    ].filter(Boolean)
  }
  return props.place.changed ? [['whatChanged', named(props.place.changed.parts)], ['whenChanged', day(props.place.changed.at)]] : []
})
/** The words change with who reads them. */
const say = (name, named = {}) => t(`requirementOutline.news.${name}${props.team ? 'Team' : ''}`, named)
/** Its own way out is at the end of the old text, and leaves the reader where the new one goes on. */
async function close() {
  open.value = false
  await nextTick()
  toggle.value?.$el.focus()
}
</script>

<template>
  <section v-if="rows.length" class="space-y-2 rounded-xl border border-border-default bg-info-soft p-3 sm:p-4" data-testid="requirement-news">
    <h6 class="font-semibold">{{ t(before ? 'requirementOutline.news.version' : 'requirementOutline.news.changed') }}</h6>
    <dl class="space-y-1">
      <div v-for="[name, value] in rows" :key="name"><dt class="inline font-semibold">{{ t('requirementOutline.news.' + name) }}:</dt>{{ ' ' }}<dd class="inline">{{ value }}</dd></div>
    </dl>
    <p v-if="before && !team" class="text-text-muted">{{ t('requirementOutline.news.readAgain') }}</p>
    <template v-if="before">
      <BaseButton ref="toggle" unstyled type="button" class="inline-flex min-h-8 items-center gap-2 text-left text-text-brand underline-offset-2 hover:underline"
        :aria-expanded="open" :aria-controls="id" data-testid="requirement-approved-text" @click="open = !open">
        <ChevronRightIcon class="h-4 w-4 shrink-0 motion-safe:transition-transform" :class="{ 'rotate-90': open }" aria-hidden="true" />
        {{ say('seeApproved') }}
      </BaseButton>
      <!-- It is the old text, so it does not look like the one that has to be tested. -->
      <BaseCollapse :id="id" :open="open">
        <article v-if="open" class="space-y-4 rounded-xl border-2 border-dashed border-text-subtle/50 bg-surface-muted p-3 text-text-muted sm:p-4" :aria-labelledby="id + 'title'" data-testid="requirement-approved-content">
          <header class="flex items-start gap-2 border-b border-text-subtle/30 pb-3">
            <ArchiveBoxIcon class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div class="min-w-0 space-y-0.5">
              <p :id="id + 'title'" class="font-semibold text-text-default">{{ say('approvedOn', { day: formatDayMonth(before.at, { locale: language }) }) }}</p>
              <p>{{ say('approvedNote') }}</p>
            </div>
          </header>
          <p class="font-semibold [overflow-wrap:anywhere]">{{ before.content.title }}</p>
          <RequirementBody :content="before.content" quiet />
          <BaseButton size="sm" variant="secondary" data-testid="requirement-approved-close" @click="close">{{ t('requirementOutline.news.closeApproved') }}</BaseButton>
        </article>
      </BaseCollapse>
    </template>
  </section>
  <p v-if="before" class="border-l-4 border-primary pl-3 font-semibold" data-testid="requirement-in-force">{{ say('inForce') }}</p>
</template>
