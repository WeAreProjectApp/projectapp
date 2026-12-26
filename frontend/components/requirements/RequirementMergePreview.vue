<script setup>
import RequirementDataMove from './RequirementDataMove.vue'
defineProps({
  preview: { type: Object, required: true }, modelValue: Boolean, disabled: Boolean,
})
const emit = defineEmits(['update:modelValue'])
</script>

<template>
  <aside class="my-3 space-y-2 break-words rounded-lg border border-border-default p-3 text-sm">
    <template v-if="preview.incoming.length">
      <h3 class="font-semibold">Fusión del catálogo de requerimientos</h3>
      <p>Si coinciden las claves, se conservarán los nombres y las reglas del proyecto de destino.</p>
      <ul class="list-disc pl-5">
        <li v-for="item in preview.collisions" :key="item.key">
          {{ item.incoming }} → {{ item.existing }} ({{ item.key }})
          <span v-if="item.subcategories.length"> · {{ item.subcategories.join(', ') }}</span>
        </li>
      </ul>
      <p v-if="!preview.collisions.length">Se agregarán las categorías sin coincidencias.</p>
    </template>
    <h3 v-else class="font-semibold">Datos de prueba generales del levantamiento</h3>
    <RequirementDataMove v-if="preview.test_data" :move="preview.test_data" :live="preview.client_reads_target" />
    <label class="flex items-start gap-2">
      <input type="checkbox" :checked="modelValue" :disabled="disabled" @change="emit('update:modelValue', $event.target.checked)">
      {{ preview.incoming.length ? `Confirmo la fusión del catálogo (${preview.incoming.length} categorías)` : 'Confirmo que estos datos pasan al proyecto' }}
    </label>
  </aside>
</template>
