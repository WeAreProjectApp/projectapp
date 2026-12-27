<template>
  <div class="max-h-[50dvh] shrink-0 overflow-y-auto px-4 py-3 text-sm text-text-default panel-portrait:px-6">
    <BaseAlert ref="box" tabindex="-1" variant="warning" title="Todavía no se ha guardado" data-testid="requirement-reach">
      <p>{{ answer.detail }}</p>
      <ul v-if="used.length" class="my-2 list-disc space-y-1 pl-5">
        <li v-for="entry in used" :key="entry.id" class="[overflow-wrap:anywhere]"><strong>{{ entry.label || 'Sin nombre' }}</strong> · {{ entry.used_by.join(', ') }}</li>
      </ul>
      <div class="mt-3 flex flex-wrap gap-2">
        <BaseButton size="sm" :loading="saving" data-testid="requirement-reach-confirm" @click="emit('confirm', { confirm: true, preview_hash: answer.preview_hash })">{{ confirmText }}</BaseButton>
        <BaseButton size="sm" variant="secondary" data-testid="requirement-reach-stay" @click="emit('stay')">Seguir editando</BaseButton>
      </div>
    </BaseAlert>
  </div>
</template>

<script setup>
/** What a change is about to do, said by the server before it saves: what the client already reads and what goes with it. */
import { computed, onMounted, ref } from 'vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseButton from '~/components/base/BaseButton.vue';

const props = defineProps({
  /** { detail, preview, preview_hash } */
  answer: { type: Object, required: true },
  confirmText: { type: String, default: 'Guardar y mostrarlo' },
  saving: Boolean,
});
const emit = defineEmits(['confirm', 'stay']);
const box = ref(null);
const used = computed(() => props.answer.preview?.removed || []);
onMounted(() => box.value?.$el.focus());
</script>
