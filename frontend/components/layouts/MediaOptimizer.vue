<template>
  <div style="display: none;">
    <!-- Componente invisible que optimiza la carga de medios -->
  </div>
</template>

<script setup>
import { onMounted } from 'vue';

// Pistas de carga para los medios que no traen las suyas. No apaga videos: uno
// sin fuente no vuelve hasta recargar la página, y de lo que no se ve ya se
// ocupa el navegador.
onMounted(() => {
  setTimeout(() => {
    document.querySelectorAll('img').forEach(img => {
      if (!img.hasAttribute('loading')) {
        img.setAttribute('loading', 'lazy');
      }
      if (!img.hasAttribute('decoding')) {
        img.setAttribute('decoding', 'async');
      }
    });

    document.querySelectorAll('video').forEach(video => {
      if (!video.hasAttribute('preload')) {
        video.setAttribute('preload', 'metadata');
      }
    });
  }, 500);
});
</script>
