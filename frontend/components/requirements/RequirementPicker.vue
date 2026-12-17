<script setup>
import { computed, ref, watch } from 'vue'
import { normalize } from '~/utils/requirementFilters'

const props = defineProps({
  options: { type: Array, required: true }, modelValue: { type: Array, required: true },
  label: { type: String, required: true }, multiple: Boolean, canCreate: Boolean,
})
const emit = defineEmits(['update:modelValue', 'create'])
const search = ref('')
const details = ref(null)
const visible = computed(() => props.options.filter(o => normalize(o.name).includes(normalize(search.value))))
const names = computed(() => props.options.filter(o => props.modelValue.includes(o.key)).map(o => o.name))
function choose(key) {
  const active = props.modelValue.includes(key)
  const next = active ? props.modelValue.filter(k => key !== k) : [...props.modelValue, key]
  emit('update:modelValue', props.multiple ? next : [key])
  if (!props.multiple) close()
}
function close() {
  details.value.open = false
  details.value.querySelector('summary').focus()
}
watch(() => props.options, () => { search.value = '' })
</script>

<template>
  <details ref="details" class="min-w-0 rounded-lg border border-border-default bg-surface p-2" @keydown.esc.stop="close">
    <summary class="cursor-pointer break-words text-sm font-medium">{{ label }} · {{ names.join(', ') || 'Elegir' }}</summary>
    <input v-model="search" type="search" :aria-label="'Buscar ' + label" placeholder="Buscar…" class="my-2 w-full rounded border border-border-default bg-surface p-2">
    <div class="max-h-48 overflow-auto">
      <label v-for="o in visible" :key="o.key" class="flex cursor-pointer items-center gap-2 rounded px-2 py-2 hover:bg-surface-raised">
        <input type="checkbox" :checked="modelValue.includes(o.key)" @change="choose(o.key)">
        <span class="min-w-0 break-words">{{ o.name }}{{ o.archived ? ' · Archivada' : '' }}</span>
        <span v-if="o.count != null" class="ml-auto tabular-nums">{{ o.count }}</span>
      </label>
      <p v-if="!visible.length" class="p-2 text-text-muted">Sin coincidencias</p>
    </div>
    <button v-if="canCreate" type="button" class="p-2 underline" @click="emit('create', search)">Crear subcategoría…</button>
  </details>
</template>
