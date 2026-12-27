<script setup>
defineProps({ message: { type: String, required: true } })
defineEmits(['retry'])
</script>

<template>
  <BaseAlert variant="danger">
    {{ message }}
    <BaseButton unstyled type="button" class="ml-1 font-semibold underline" @click="$emit('retry')">Reintentar</BaseButton>
  </BaseAlert>
</template>
