<template>
  <nav
    v-if="(!isFirst && !hideLeft) || !isLast"
    class="proposal-section-navigation"
    :aria-label="language === 'es' ? 'Navegación de secciones' : 'Section navigation'"
  >
    <button
      v-if="!isFirst && !hideLeft"
      type="button"
      data-testid="nav-prev"
      class="nav-side nav-side--left group"
      :class="{ 'nav-blink': blinkPrev }"
      :title="prevTitle"
      :aria-label="previousLabel"
      @click="$emit('prev')"
    >
      <svg aria-hidden="true" class="h-5 w-5 shrink-0 transition-transform group-hover:-translate-x-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
      </svg>
      <span class="nav-label" aria-hidden="true">{{ previousLabel }}</span>
    </button>

    <button
      v-if="!isLast"
      type="button"
      data-testid="nav-next"
      class="nav-side nav-side--right group"
      :class="{ 'nav-blink': blinkNext }"
      :title="nextTitle"
      :aria-label="nextLabel"
      @click="$emit('next')"
    >
      <span class="nav-label" aria-hidden="true">{{ nextLabel }}</span>
      <svg aria-hidden="true" class="h-5 w-5 shrink-0 transition-transform group-hover:translate-x-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
      </svg>
    </button>
  </nav>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  prevTitle: { type: String, default: '' },
  nextTitle: { type: String, default: '' },
  isFirst: { type: Boolean, default: false },
  isLast: { type: Boolean, default: false },
  hideLeft: { type: Boolean, default: false },
  blinkNext: { type: Boolean, default: false },
  blinkPrev: { type: Boolean, default: false },
  language: { type: String, default: 'es' },
});

defineEmits(['prev', 'next']);

const previousLabel = computed(() => props.language === 'es' ? 'Anterior' : 'Previous');
const nextLabel = computed(() => props.language === 'es' ? 'Siguiente' : 'Next');
</script>

<style scoped>
.proposal-section-navigation {
  display: grid;
  grid-template-columns: repeat(2, minmax(2.75rem, max-content));
  justify-content: center;
  gap: 0.75rem;
  padding-block: 0.5rem max(0.5rem, env(safe-area-inset-bottom));
}

.nav-side {
  display: inline-flex;
  min-inline-size: 2.75rem;
  min-block-size: 2.75rem;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  padding-inline: 0.5rem;
  border: 1px solid var(--color-border);
  border-radius: 9999px;
  color: rgb(var(--color-text-brand-rgb));
  background: rgb(var(--color-surface-rgb));
  pointer-events: auto;
}

.nav-side:hover {
  background: rgb(var(--color-surface-muted-rgb));
}

.nav-side:focus-visible {
  outline: 2px solid rgb(var(--color-focus-ring-rgb));
  outline-offset: 2px;
}

.nav-side--left { grid-column: 1; }
.nav-side--right { grid-column: 2; }

.nav-label {
  display: none;
  font-size: 0.75rem;
  font-weight: 500;
}

.nav-blink {
  animation: navDoublePulse 3.6s ease-in-out;
}

@media (prefers-reduced-motion: reduce) {
  .nav-blink { animation: none; }
}

@keyframes navDoublePulse {
  0%, 24%, 54%, 100% { box-shadow: none; }
  10%, 38% { box-shadow: 0 0 0.875rem 0.3125rem rgb(var(--color-focus-ring-rgb) / 0.25); }
}
</style>
