<script setup>
defineProps({
  fit: { type: Boolean, default: false },
})
</script>

<template>
  <div
    class="shrink-0 border-t border-border-muted bg-surface px-4 py-4 panel-portrait:px-6"
    :class="fit
      ? 'base-modal-actions--fit'
      : 'base-modal-actions--standard flex flex-col-reverse gap-2 panel-portrait:flex-row panel-portrait:flex-wrap panel-portrait:justify-end'"
    data-testid="base-modal-actions"
  >
    <div v-if="fit" class="base-modal-actions__buttons flex flex-col gap-2">
      <slot />
    </div>
    <slot v-else />
  </div>
</template>

<style scoped>
.base-modal-actions--fit {
  container: modal-actions / inline-size;
}

/* Leave space for the three labels, button padding and gaps before using a row. */
@container modal-actions (min-width: 32rem) {
  .base-modal-actions__buttons {
    flex-direction: row;
    justify-content: flex-end;
  }
}

@media (max-width: 639px) {
  .base-modal-actions--standard :deep(.base-button:not(.base-button--link)) {
    width: 100%;
  }
}
</style>
