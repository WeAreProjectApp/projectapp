<script setup>
/**
 * A few lines at the top of a page about how to use it. It covers nothing, opens the
 * first time and stays closed for whoever closes it, or already took the tour of that page.
 */
import { ref, useId, watch } from 'vue'
import { ChevronDownIcon, QuestionMarkCircleIcon } from '@heroicons/vue/24/outline'
import BaseButton from '~/components/base/BaseButton.vue'
import BaseCollapse from '~/components/base/BaseCollapse.vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'

const props = defineProps({
  /** Names the memory of this guide in the browser, apart for each user. */
  name: { type: String, required: true },
  title: { type: String, required: true },
  /** Lines in order: { name?, text }. */
  lines: { type: Array, required: true },
  numbered: Boolean,
  /** Whoever reads it already took the tour of this page. */
  known: Boolean,
  level: { type: Number, default: 3 },
})
const id = useId()
const key = `platform_guide_closed:${props.name}:${usePlatformAuthStore().user?.user_id ?? ''}`

/** Without storage the guide still works: it just opens again next time. */
function memory(action) {
  try { return action(localStorage) } catch { return null }
}
const open = ref(!props.known && memory(storage => storage.getItem(key)) === null)
watch(() => props.known, known => { if (known) open.value = false })
function toggle() {
  open.value = !open.value
  memory(storage => (open.value ? storage.removeItem(key) : storage.setItem(key, '1')))
}
</script>

<template>
  <section class="rounded-xl border border-border-default bg-surface-raised text-sm text-text-default" :data-testid="'platform-guide-' + name">
    <component :is="'h' + level">
      <BaseButton unstyled type="button" class="flex min-h-11 w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left font-semibold sm:px-4"
        :aria-expanded="open" :aria-controls="id" @click="toggle">
        <QuestionMarkCircleIcon class="h-4 w-4 shrink-0 text-text-brand" aria-hidden="true" />
        <span class="min-w-0 flex-1">{{ title }}</span>
        <ChevronDownIcon class="h-4 w-4 shrink-0 motion-safe:transition-transform" :class="{ 'rotate-180': open }" aria-hidden="true" />
      </BaseButton>
    </component>
    <BaseCollapse :id="id" :open="open">
      <component :is="numbered ? 'ol' : 'ul'" class="space-y-1.5 px-3 pb-4 pl-9 leading-relaxed marker:font-semibold marker:text-text-default sm:pl-10"
        :class="numbered ? 'list-decimal' : 'list-disc'">
        <li v-for="line in lines" :key="line.text" class="pl-1"><strong v-if="line.name" class="font-semibold">{{ line.name }}</strong> {{ line.text }}</li>
      </component>
    </BaseCollapse>
  </section>
</template>
