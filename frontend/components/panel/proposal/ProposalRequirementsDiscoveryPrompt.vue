<template>
  <div class="space-y-4">
    <p class="text-sm text-text-muted">
      Usa el Prompt con la propuesta comercial y el detalle técnico. Incorpora el objeto devuelto al JSON de la propuesta.
    </p>
    <div class="flex flex-wrap gap-2">
      <BaseButton variant="secondary" size="md" @click="copyPrompt">Copiar Prompt</BaseButton>
      <BaseButton variant="secondary" size="md" @click="downloadPrompt">Descargar Prompt</BaseButton>
    </div>
    <BaseTextarea
      :model-value="prompt"
      readonly
      rows="14"
      label="Prompt de levantamiento de requerimientos"
      data-testid="requirements-discovery-prompt"
    />
  </div>
</template>

<script setup>
import { usePanelNotify } from '~/composables/usePanelNotify';
import { downloadBlob } from '~/utils/downloadFile';

const notify = usePanelNotify();
const prompt = [
  '# Levantamiento de requerimientos',
  '',
  'Usa el JSON comercial de la propuesta y su detalle técnico completo. Si falta uno de estos insumos, pídelo antes de generar el documento.',
  'Describe qué hará la solución y sus resultados verificables. Mantén el alcance comercial, el comportamiento acordado y los identificadores de los insumos.',
  'Identifica cada compromiso nuevo como pendiente de validación. Señala diferencias entre los insumos para revisarlas.',
  '',
  'Usa Markdown con un encabezado de nivel 3 por requerimiento, por ejemplo «### REQ-001 — Nombre». Asigna IDs únicos y estables.',
  'Incluye un bloque «**Descripción**» y un bloque «**Resultado esperado**» con contenido comprobable en cada requerimiento.',
  'Para cada actor, incluye «**Rol: Nombre**», «**Qué puede hacer**» y «**Qué puede ver**». Indica su resultado particular cuando corresponda.',
  'Para procesos e integraciones, incluye «**Evento desencadenante**» y «**Workflow**» con pasos numerados, condiciones, validaciones y excepciones aplicables. Cubre también procesos automáticos.',
  'Si la propuesta está en inglés, usa Description, Expected result, Role, What they can do, What they can see, Trigger y Workflow.',
  'Usa los IDs de items y épicas vigentes al citar el alcance. Conserva las referencias útiles y evita duplicar las decisiones de arquitectura.',
  '',
  'Devuelve sólo un objeto JSON válido con la clave requirementsDiscovery. Dentro, incluye schema_version con valor 1 y markdown con el documento completo como cadena JSON.',
  'Para actualizar un documento existente, conserva el valor revision del bloque obtenido en la exportación vigente.',
].join('\n');

async function copyPrompt() {
  try {
    await navigator.clipboard.writeText(prompt);
    notify.success({ title: 'Prompt copiado.' });
  } catch {
    notify.error({ title: 'No se pudo copiar el Prompt.' });
  }
}

function downloadPrompt() {
  downloadBlob(new Blob([prompt], { type: 'text/markdown;charset=utf-8' }), 'prompt-levantamiento-requerimientos.md');
}
</script>
