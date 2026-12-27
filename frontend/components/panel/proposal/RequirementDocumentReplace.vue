<template>
  <BaseModal :model-value="true" kind="form-wide" :close-on-backdrop="false" title-id="requirement-document-title" @update:model-value="close">
    <form class="flex h-dvh min-h-0 flex-col panel-portrait:h-auto panel-portrait:max-h-[90dvh]" data-testid="requirement-document-replace" @submit.prevent="changes ? send() : review()">
      <header class="shrink-0 space-y-1 border-b border-border-muted px-4 py-4 panel-portrait:px-6">
        <h2 id="requirement-document-title" class="text-lg font-semibold text-text-default">{{ exists ? 'Reemplazar con un documento' : 'Cargar un documento' }}</h2>
        <p class="text-sm text-text-muted">Cada caso se reconoce por su código. Los datos de prueba y las notas internas que ya están guardados no se tocan si el documento no los trae.</p>
      </header>
      <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 text-sm text-text-default panel-portrait:px-6">
        <p v-if="error" ref="said" role="alert" tabindex="-1" class="text-danger-strong">{{ error }}</p>
        <BaseAlert v-if="problems.length" ref="said" tabindex="-1" variant="danger" title="Corrige esto en el documento" data-testid="requirement-document-problems">
          <ul class="list-disc space-y-1 pl-5"><li v-for="(problem, index) in problems" :key="index"><strong>Renglón {{ problem.line }}:</strong> {{ problem.message }}</li></ul>
        </BaseAlert>

        <template v-if="!changes">
          <BaseFormField label="Archivo .md" :for="id + 'file'" hint="O pégalo abajo.">
            <input :id="id + 'file'" type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" class="block w-full min-w-0 text-sm" data-testid="requirement-document-file" @change="open">
          </BaseFormField>
          <BaseFormField label="Documento" :for="id + 'text'" required>
            <BaseTextarea :id="id + 'text'" v-model="markdown" rows="14" class="font-mono" data-testid="requirement-document-text" />
          </BaseFormField>
        </template>
        <section v-else ref="said" tabindex="-1" class="space-y-4 outline-none" data-testid="requirement-document-changes">
          <BaseAlert v-if="closed.length" variant="danger" title="No se puede guardar así">
            <p>El cliente ya aprobó {{ closed.join(', ') }}. {{ closed.length > 1 ? 'Déjalos como estaban en el documento, o crea una versión nueva de cada uno' : 'Déjalo como estaba en el documento, o crea una versión nueva' }} en «Por categorías».</p>
          </BaseAlert>
          <p v-if="nothing" class="font-semibold">El documento dice lo mismo que ya está guardado.</p>
          <div v-for="group in groups" :key="group.name" class="space-y-1">
            <h3 class="font-semibold">{{ group.name }} · {{ group.rows.length }}</h3>
            <ul class="list-disc space-y-1 pl-5">
              <li v-for="row in group.rows" :key="row.req_id" class="[overflow-wrap:anywhere]"><strong>{{ row.req_id }}</strong> · {{ row.title }}<template v-if="row.parts?.length">: {{ row.parts.map((part) => PARTS[part]).join(', ') }}</template><BaseBadge v-if="row.approved" variant="success" class="ml-1">Aprobado</BaseBadge><BaseBadge v-else-if="row.status" class="ml-1">{{ STATES[row.status] }}</BaseBadge></li>
            </ul>
          </div>
          <p v-if="changes.texts"><strong>También cambian</strong> los textos que no son casos, como la introducción o los títulos.</p>
        </section>
      </div>
      <RequirementReach v-if="asked" :answer="asked" :saving="saving" confirm-text="Reemplazar" @confirm="send($event)" @stay="asked = null" />
      <BaseModalActions>
        <BaseButton variant="ghost" @click="changes ? (changes = asked = null) : close()">{{ changes ? 'Volver al documento' : 'Cancelar' }}</BaseButton>
        <BaseButton v-if="!changes" type="submit" :loading="saving" :disabled="!markdown.trim()" disabled-reason="Pega el documento o elige su archivo." data-testid="requirement-document-review">Ver qué cambia</BaseButton>
        <!-- While it asks, only the button of the notice replaces. -->
        <BaseButton v-else-if="!closed.length && !nothing && !asked" type="submit" :loading="saving" data-testid="requirement-document-save">{{ exists ? 'Reemplazar' : 'Guardar' }}</BaseButton>
      </BaseModalActions>
    </form>
  </BaseModal>
</template>

<script setup>
/** A whole document in two steps: first what it would add, change and withdraw, and only then it is saved. */
import { computed, nextTick, ref, useId } from 'vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseBadge from '~/components/base/BaseBadge.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseFormField from '~/components/base/BaseFormField.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import BaseTextarea from '~/components/base/BaseTextarea.vue';
import RequirementReach from '~/components/panel/proposal/RequirementReach.vue';
import { normalizeApiError } from '~/stores/services/normalize_api_error';

const PARTS = {
  title: 'el título', description: 'la descripción', roles: 'quién lo hace', workflows: 'los pasos', expected_result: 'el resultado esperado', test_data: 'sus datos de prueba',
};

/** One that comes back keeps the state that the client had left it in. */
const STATES = { in_review: 'En revisión', objected: 'Con observaciones', rejected: 'Rechazado' };

const props = defineProps({
  /** { validate, saveDocument } */
  api: { type: Object, required: true },
  /** The document in force, or null when the proposal has none yet: { revision } */
  current: { type: Object, default: null },
  categoriesEtag: { type: String, default: '' },
});
const emit = defineEmits(['close', 'saved']);
const id = useId();
const markdown = ref('');
const changes = ref(null);
const problems = ref([]);
const error = ref('');
const asked = ref(null);
const saving = ref(false);
const said = ref(null);
const exists = Boolean(props.current);
const closed = computed(() => [...changes.value.changed, ...changes.value.withdrawn].filter((row) => row.approved).map((row) => row.req_id));
const groups = computed(() => [['Entran', 'added'], ['Vuelven', 'returned'], ['Cambian', 'changed'], ['Se retiran', 'withdrawn']]
  .map(([name, key]) => ({ name, rows: changes.value[key] })).filter((group) => group.rows.length));
const nothing = computed(() => !groups.value.length && !changes.value.texts && !changes.value.moved.length);

async function look() {
  await nextTick();
  (said.value?.$el || said.value)?.focus();
}
async function open(event) {
  const file = event.target.files?.[0];
  if (file) markdown.value = await file.text();
}
async function attempt(action, fallback) {
  saving.value = true;
  error.value = '';
  problems.value = [];
  try { await action(); } catch (failure) {
    const answer = failure.response?.data;
    asked.value = answer?.code === 'cases_confirmation_required' ? answer : null;
    if (asked.value) return;
    problems.value = answer?.diagnostics || [];
    if (!problems.value.length) error.value = normalizeApiError(failure, fallback).message;
    changes.value = null;
  } finally {
    saving.value = false;
    if (!asked.value) await look();
  }
}
const review = () => attempt(async () => {
  const report = await props.api.validate(markdown.value);
  if (report.valid) changes.value = report.changes;
  else problems.value = report.diagnostics;
}, 'No se pudo leer el documento. Vuelve a intentarlo.');
const send = (confirmation = {}) => attempt(async () => {
  const result = await props.api.saveDocument({
    schema_version: 1, markdown: markdown.value, ...(exists ? { revision: props.current.revision } : {}),
    ...(props.categoriesEtag ? { categories_etag: props.categoriesEtag } : {}), ...confirmation,
  }, exists);
  emit('saved', result);
}, 'No se pudo guardar el documento. Vuelve a intentarlo.');
const close = () => emit('close');
</script>
