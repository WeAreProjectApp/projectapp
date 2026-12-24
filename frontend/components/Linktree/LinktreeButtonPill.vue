<template>
  <component
    :is="isInteractive ? 'button' : 'a'"
    :type="isInteractive ? 'button' : undefined"
    :href="destination"
    :target="isExternal ? '_blank' : undefined"
    :rel="isExternal ? 'noopener' : undefined"
    class="lt-btn"
    :class="[`lt-btn--${button.tier}`, { 'lt-btn--pending': button.is_pending }]"
    :data-testid="`linktree-button-${button.id ?? button.action}`"
    @click="onClick"
  >
    <LinktreeIcon :name="button.resolved_icon" :size="button.tier === 'primary' ? 18 : 17" />
    <span class="lt-btn__label">{{ button.label }}</span>
    <span v-if="button.is_pending" class="lt-btn__pending-tag">PENDIENTE</span>
    <LinktreeIcon
      v-else-if="button.tier === 'row'"
      name="arrow-up-right"
      :size="15"
      class="lt-btn__arrow"
    />
  </component>
</template>

<script setup>
import { computed } from 'vue';
import { safeHref } from '~/utils/safeHref';
import LinktreeIcon from './LinktreeIcon.vue';

const props = defineProps({
  button: { type: Object, required: true },
});
const emit = defineEmits(['action']);

// vcard / pwa-install buttons act in-page; url / mailto buttons navigate.
const isInteractive = computed(
  () => ['download-vcard', 'pwa-install'].includes(props.button.kind) || props.button.is_pending
);
const destination = computed(() => {
  const { href } = props.button;
  return !isInteractive.value && href && safeHref(href) ? href : undefined;
});
const isExternal = computed(() => /^https?:/i.test(destination.value || ''));

const onClick = (event) => {
  if (props.button.is_pending) {
    event.preventDefault();
    return;
  }
  if (isInteractive.value) emit('action', props.button);
};
</script>

<style scoped>
/* Inherits the card’s custom palette. */
.lt-btn {
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  border-radius: 999px;
  font-family: inherit;
  font-size: 14px;
  font-weight: 500;
  text-decoration: none;
  cursor: pointer;
  background: transparent;
  transition: background 120ms ease-out, border-color 120ms ease-out,
    color 120ms ease-out, transform 120ms ease-out;
}
.lt-btn__label { min-width: 0; overflow-wrap: anywhere; }

.lt-btn--primary {
  padding: 17px 24px;
  background: var(--lt-accent, #f0ff3d);
  border: none;
  color: var(--lt-button-text, #001713);
  font-size: 15px;
  font-weight: 700;
}
.lt-btn--primary:hover { background: var(--lt-text, #ffffff); }
.lt-btn--primary:active { transform: scale(0.97); }

.lt-btn--featured {
  padding: 16px 22px;
  border: 1px solid var(--lt-accent, #f0ff3d);
  color: var(--lt-accent, #f0ff3d);
  font-size: 15px;
}
.lt-btn--featured:hover { background: var(--lt-accent-soft, rgba(240, 255, 61, 0.12)); }

.lt-btn--pair {
  flex: 1;
  padding: 16px 12px;
  gap: 8px;
  border: 1px solid var(--lt-accent, #f0ff3d);
  color: var(--lt-accent, #f0ff3d);
}
.lt-btn--pair:hover { background: var(--lt-accent-soft, rgba(240, 255, 61, 0.12)); }

.lt-btn--row {
  justify-content: flex-start;
  gap: 12px;
  padding: 15px 22px;
  border: 1px solid var(--lt-muted-border, rgba(128, 148, 144, 0.34));
  color: var(--lt-text, #ffffff);
}
.lt-btn--row:hover { border-color: var(--lt-accent, #f0ff3d); color: var(--lt-accent, #f0ff3d); }
.lt-btn--row .lt-btn__label { flex: 1; text-align: left; }
.lt-btn__arrow { color: var(--lt-muted, #809490); flex: 0 0 auto; }

/* Unresolved destination: dashed gray, never lemon (design rule). */
.lt-btn--pending,
.lt-btn--pending:hover {
  background: transparent;
  border: 1px dashed var(--lt-muted-pending, rgba(128, 148, 144, 0.6));
  color: var(--lt-muted, #809490);
  cursor: default;
  transform: none;
}
.lt-btn__pending-tag {
  font-size: 9px;
  font-weight: 500;
  letter-spacing: 1.4px;
  color: var(--lt-muted, #809490);
}
</style>
