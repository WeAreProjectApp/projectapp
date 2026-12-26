<script setup>
/** What happens to the test data when two catalogs or two subcategories become one. */
defineProps({ move: { type: Object, required: true }, live: Boolean })
</script>

<template>
  <div class="space-y-1" data-testid="requirement-data-move">
    <p>Datos de prueba que se agregan al destino: {{ move.moved }}.<template v-if="move.repeated"> Ya estaban y no se repiten: {{ move.repeated }}.</template></p>
    <p v-if="move.only_password_differs.length">Quedarán dos veces, con distinta contraseña: {{ move.only_password_differs.join(', ') }}.</p>
    <p v-if="live"><strong>El cliente ya lee el levantamiento de ese proyecto:</strong> verá estos datos al confirmar.</p>
  </div>
</template>
