<template>
  <p v-if="error" role="alert" data-testid="contact-submit-error">
    {{ $t(error.code === 'contact_limit' ? 'contact.form.limit' : 'contact.form.error') }}
  </p>
</template>

<script setup>
// `error` is what the form got back from its own submission. The contacts store
// is shared by every contact form on the page, so its error is not used here: a
// failure in the menu dialog would also show in the form behind it.
defineProps({
  error: { type: [Object, String], default: null },
})
</script>
