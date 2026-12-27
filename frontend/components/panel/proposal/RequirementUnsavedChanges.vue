<template>
  <div class="shrink-0 px-4 py-3 panel-portrait:px-6">
    <BaseAlert ref="box" tabindex="-1" variant="warning" title="Tienes cambios sin guardar" data-testid="requirement-unsaved">
      <div class="mt-2 flex flex-wrap gap-2">
        <BaseButton size="sm" variant="danger" data-testid="requirement-discard" @click="emit('discard')">Descartar</BaseButton>
        <BaseButton size="sm" variant="secondary" data-testid="requirement-stay" @click="emit('stay')">Seguir editando</BaseButton>
      </div>
    </BaseAlert>
  </div>
</template>

<script setup>
/** Beside the buttons, where whoever pressed «Cancelar» is looking, and with the focus. A long form would hide it above. */
import { onMounted, ref } from 'vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseButton from '~/components/base/BaseButton.vue';

const emit = defineEmits(['discard', 'stay']);
const box = ref(null);
onMounted(() => box.value?.$el.focus());
</script>
