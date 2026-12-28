<script setup>
/** The server did not say whether this person can see the page. It never offers to go on without knowing. */
defineProps({ checking: { type: Boolean, default: false } })
defineEmits(['retry', 'logout'])
const { t } = useI18n()
</script>

<template>
  <section role="alert" class="mx-auto w-full max-w-lg space-y-4 rounded-3xl border border-border-default bg-surface p-6" data-testid="platform-access-unchecked">
    <h1 class="text-xl font-semibold text-text-default">{{ t('platformFeatures.uncheckedTitle') }}</h1>
    <p class="text-text-muted">{{ t('platformFeatures.uncheckedHint') }}</p>
    <div class="flex flex-wrap gap-3">
      <!-- It is not disabled while it checks: it would lose the focus, and the next Tab would lead to signing out. -->
      <BaseButton :aria-disabled="checking || undefined" :class="{ 'cursor-progress opacity-60': checking }" @click="checking || $emit('retry')">{{ t(checking ? 'platformFeatures.checking' : 'platformFeatures.retry') }}</BaseButton>
      <BaseButton variant="secondary" @click="$emit('logout')">{{ t('platformFeatures.signOut') }}</BaseButton>
    </div>
  </section>
</template>
