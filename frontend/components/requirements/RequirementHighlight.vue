<script setup>
import { highlighted } from '~/utils/requirementFilters'

defineProps({ text: { type: String, default: '' }, search: { type: String, default: '' } })
</script>

<template>
  <template v-for="(part, index) in highlighted(text, search)" :key="index"><mark v-if="index % 2">{{ part }}</mark><template v-else>{{ part }}</template></template>
</template>
