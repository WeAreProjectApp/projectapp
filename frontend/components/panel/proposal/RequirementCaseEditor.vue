<template>
  <BaseModal :model-value="true" kind="form-wide" :close-on-backdrop="false" title-id="requirement-case-editor-title" @update:model-value="close">
    <form class="flex h-dvh min-h-0 flex-col panel-portrait:h-auto panel-portrait:max-h-[90dvh]" data-testid="requirement-case-editor" @keydown.enter="keepWriting" @submit.prevent="submit(base)">
      <header class="shrink-0 space-y-1 border-b border-border-muted px-4 py-4 panel-portrait:px-6">
        <h2 id="requirement-case-editor-title" class="text-lg font-semibold text-text-default">{{ requirement ? 'Editar ' + requirement.id : 'Nuevo caso' }}</h2>
        <p class="text-sm text-text-muted">{{ requirement ? 'El código no cambia nunca.' : 'El código se pone solo al guardar.' }}<template v-if="placeName"> Queda en {{ placeName }}.</template></p>
      </header>

      <div class="min-h-0 flex-1 space-y-6 overflow-y-auto px-4 py-4 text-sm text-text-default panel-portrait:px-6">
        <BaseAlert v-if="live" variant="warning">El cliente ya ve este levantamiento. Verá estos cambios en cuanto los guardes.</BaseAlert>
        <BaseAlert v-if="conflict" ref="conflictBox" tabindex="-1" variant="warning" title="Alguien cambió este caso mientras lo editabas" data-testid="requirement-case-conflict">
          <p>Tu borrador sigue aquí. Cambió {{ conflictParts }}.</p>
          <div class="mt-2 flex flex-wrap gap-2">
            <BaseButton size="sm" :loading="saving" data-testid="requirement-case-overwrite" @click="submit(conflict.etag)">Guardar mi borrador</BaseButton>
            <BaseButton size="sm" variant="secondary" data-testid="requirement-case-take-current" @click="takeCurrent">Usar lo que hay ahora</BaseButton>
          </div>
        </BaseAlert>
        <p v-if="error" ref="errorLine" role="alert" tabindex="-1" class="text-danger-strong">{{ error }}</p>

        <BaseFormField label="Título" :for="id + 'title'" required>
          <BaseInput :id="id + 'title'" v-model="draft.title" maxlength="300" required placeholder="Reservar un libro prestado" data-testid="requirement-case-title" />
        </BaseFormField>
        <BaseFormField label="Descripción" :for="id + 'description'" hint="Qué es, en pocas frases. Admite negrita, listas y enlaces.">
          <BaseTextarea :id="id + 'description'" v-model="draft.description" rows="4" data-testid="requirement-case-description" />
        </BaseFormField>

        <fieldset class="space-y-3" data-testid="requirement-case-roles">
          <legend class="font-semibold">Quién lo hace</legend>
          <div v-for="(role, index) in draft.roles" :key="role.key" class="space-y-3 rounded-xl border border-border-default p-3 sm:p-4">
            <div class="flex items-end gap-2">
              <BaseFormField class="min-w-0 flex-1" label="Rol" :for="role.key + '-name'">
                <BaseInput :id="role.key + '-name'" v-model="role.name" placeholder="Lector" />
              </BaseFormField>
              <BaseActionButton action="remove" :label="'Quitar el rol ' + (index + 1)" @click="draft.roles.splice(index, 1)" />
            </div>
            <div class="grid gap-3 panel-landscape:grid-cols-2">
              <BaseFormField label="Qué puede hacer" :for="role.key + '-actions'"><BaseTextarea :id="role.key + '-actions'" v-model="role.actions" rows="2" /></BaseFormField>
              <BaseFormField label="Qué puede ver" :for="role.key + '-visibility'"><BaseTextarea :id="role.key + '-visibility'" v-model="role.visibility" rows="2" /></BaseFormField>
            </div>
          </div>
          <BaseButton size="sm" variant="secondary" data-testid="requirement-case-add-role" @click="add(draft.roles, role(), '-name')">Agregar rol</BaseButton>
        </fieldset>

        <fieldset v-for="(flow, position) in draft.workflows" :key="flow.key" class="space-y-3 rounded-xl border border-border-default p-3 sm:p-4" data-testid="requirement-case-flow">
          <legend class="px-1 font-semibold">{{ draft.workflows.length > 1 ? 'Pasos del flujo ' + (position + 1) : 'Pasos' }}</legend>
          <BaseFormField label="Empieza cuando" :for="flow.key + '-trigger'">
            <BaseTextarea :id="flow.key + '-trigger'" v-model="flow.trigger" rows="1" placeholder="El lector pulsa «Reservar»." data-testid="requirement-case-trigger" />
          </BaseFormField>
          <BaseFormField v-if="flow.withNote" label="Aclaración antes de los pasos" :for="flow.key + '-note'"><BaseTextarea :id="flow.key + '-note'" v-model="flow.note" rows="2" /></BaseFormField>
          <ol class="space-y-2">
            <li v-for="(step, index) in flow.steps" :key="step.key" class="flex items-start gap-2" data-testid="requirement-case-step">
              <span class="w-6 shrink-0 pt-2 text-right font-semibold text-text-brand" aria-hidden="true">{{ index + 1 }}.</span>
              <!-- On a phone the buttons go below, so the text keeps the whole width. -->
              <div class="flex min-w-0 flex-1 flex-col sm:flex-row sm:gap-2">
                <BaseTextarea :id="step.key" v-model="step.text" class="w-full min-w-0 sm:flex-1" rows="1" :aria-label="'Paso ' + (index + 1)" />
                <span class="flex shrink-0 items-center self-end sm:self-start">
                  <BaseActionButton action="move-up" :label="'Subir el paso ' + (index + 1)" :disabled="!index" disabled-reason="Ya es el primero." @click="move(flow.steps, index, -1)" />
                  <BaseActionButton action="move-down" :label="'Bajar el paso ' + (index + 1)" :disabled="index === flow.steps.length - 1" disabled-reason="Ya es el último." @click="move(flow.steps, index, 1)" />
                  <BaseActionButton action="remove" :label="'Quitar el paso ' + (index + 1)" @click="flow.steps.splice(index, 1)" />
                </span>
              </div>
            </li>
          </ol>
          <div class="flex flex-wrap gap-2">
            <BaseButton size="sm" variant="secondary" data-testid="requirement-case-add-step" @click="add(flow.steps, step())">Agregar paso</BaseButton>
            <BaseButton v-if="!flow.withNote" size="sm" variant="ghost" @click="flow.withNote = true">Agregar una aclaración</BaseButton>
            <BaseButton v-if="draft.workflows.length > 1" size="sm" variant="ghost" @click="draft.workflows.splice(position, 1)">Quitar este flujo</BaseButton>
          </div>
        </fieldset>
        <BaseButton size="sm" variant="ghost" data-testid="requirement-case-add-flow" @click="add(draft.workflows, flowDraft(), '-trigger')">{{ draft.workflows.length ? 'Agregar otro flujo' : 'Agregar los pasos' }}</BaseButton>

        <BaseFormField label="Resultado esperado" :for="id + 'expected'" hint="Lo que debe pasar al terminar.">
          <BaseTextarea :id="id + 'expected'" v-model="draft.expected_result" rows="3" data-testid="requirement-case-expected" />
        </BaseFormField>

        <details class="rounded-xl border border-border-default bg-surface-raised p-4" :open="teamOpen">
          <summary class="cursor-pointer font-semibold">Sólo para el equipo</summary>
          <div class="space-y-3 pt-3">
            <BaseFormField label="Notas internas" :for="id + 'notes'" hint="No salen en el documento ni las ve el cliente.">
              <BaseTextarea :id="id + 'notes'" v-model="draft.internal_notes" rows="3" data-testid="requirement-case-notes" />
            </BaseFormField>
            <div class="grid gap-3 panel-landscape:grid-cols-2">
              <BaseFormField label="Módulo" :for="id + 'module'" :hint="moduleHint"><BaseInput :id="id + 'module'" v-model="draft.module" maxlength="300" data-testid="requirement-case-module" /></BaseFormField>
              <BaseFormField label="Prioridad" :for="id + 'priority'"><BaseInput :id="id + 'priority'" v-model="draft.priority" maxlength="120" /></BaseFormField>
            </div>
            <BaseFormField label="Alcance" :for="id + 'scope'"><BaseTextarea :id="id + 'scope'" v-model="draft.scope" rows="2" /></BaseFormField>
            <BaseFormField label="Verificación" :for="id + 'verification'"><BaseTextarea :id="id + 'verification'" v-model="draft.verification" rows="2" /></BaseFormField>
          </div>
        </details>
      </div>

      <RequirementUnsavedChanges v-if="leaving" @discard="emit('close')" @stay="stay" />
      <BaseModalActions>
        <BaseButton ref="cancel" variant="ghost" @click="close">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="saving" data-testid="requirement-case-save">Guardar</BaseButton>
      </BaseModalActions>
    </form>
  </BaseModal>
</template>

<script setup>
import { computed, nextTick, ref, useId } from 'vue';
import BaseActionButton from '~/components/base/BaseActionButton.vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseFormField from '~/components/base/BaseFormField.vue';
import BaseInput from '~/components/base/BaseInput.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import BaseTextarea from '~/components/base/BaseTextarea.vue';
import RequirementUnsavedChanges from '~/components/panel/proposal/RequirementUnsavedChanges.vue';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { keepWriting } from '~/utils/keepWriting';

const PARTS = {
  title: 'el título', description: 'la descripción', roles: 'quién lo hace', workflows: 'los pasos', expected_result: 'el resultado esperado',
  internal_notes: 'las notas internas', module: 'el módulo', priority: 'la prioridad', scope: 'el alcance', verification: 'la verificación',
};
const TEAM = ['internal_notes', 'module', 'priority', 'scope', 'verification'];

const props = defineProps({
  /** The case as the server has it, or null for a new one. */
  requirement: { type: Object, default: null },
  /** Where a new case goes: { after?, categories? }, and its name for whoever writes. */
  place: { type: Object, default: () => ({}) },
  placeName: { type: String, default: '' },
  /** The title that gives its module to a case in this place, if there is one above it. */
  modulePlace: { type: String, default: '' },
  live: Boolean,
  save: { type: Function, required: true },
  /** Brings this case as it is now, after somebody else changed it. */
  reload: { type: Function, required: true },
});
const emit = defineEmits(['close', 'saved']);
const id = useId();

let rows = 0;
const key = (name) => `${id}${name}-${rows += 1}`;
const role = ({ name = '', actions = '', visibility = '' } = {}) => ({ key: key('role'), name, actions, visibility });
const step = (text = '') => ({ key: key('step'), text });
const flowDraft = ({ trigger = '', note = '', steps = [''] } = {}) => ({ key: key('flow'), trigger, note, withNote: Boolean(note), steps: steps.map(step) });

/** A form of its own: whoever edits never touches what the page shows. */
function toDraft(source) {
  return {
    title: source?.title || '', description: source?.description || '', expected_result: source?.expected_result || '',
    ...Object.fromEntries(TEAM.map((name) => [name, source?.[name] || ''])),
    roles: (source ? source.roles : [{}]).map(role), workflows: (source ? source.workflows : [{}]).map(flowDraft),
  };
}
/** What the server receives. Empty rows are only space to write. */
function fieldsOf(source) {
  return {
    ...Object.fromEntries(Object.keys(PARTS).map((name) => [name, source[name]])),
    roles: source.roles.map(({ name, actions, visibility }) => ({ name, actions, visibility })).filter((row) => Object.values(row).some((text) => text.trim())),
    workflows: source.workflows.map(({ trigger, note, steps }) => ({ trigger, note, steps: steps.map((row) => row.text).filter((text) => text.trim()) }))
      .filter((flow) => flow.trigger.trim() || flow.note.trim() || flow.steps.length),
  };
}
const different = (before, after) => Object.keys(PARTS).filter((name) => JSON.stringify(before[name]) !== JSON.stringify(after[name]));

const draft = ref(toDraft(props.requirement));
const start = ref(fieldsOf(draft.value));
const base = ref(props.requirement?.etag || '');
const saving = ref(false);
const leaving = ref(false);
const cancel = ref(null);
const error = ref('');
const errorLine = ref(null);
const conflict = ref(null);
const conflictBox = ref(null);
const teamOpen = Boolean(props.requirement?.internal_notes);
let attempt = { body: '', id: '' };

const moduleHint = computed(() => (props.modulePlace
  ? `Si lo dejas vacío: ${props.modulePlace}, por el lugar donde ${props.requirement ? 'está' : 'queda'}.` : ''));
const conflictParts = computed(() => different(start.value, fieldsOf(toDraft(conflict.value))).map((name) => PARTS[name]).join(', ') || 'su lugar');

/** Whoever adds a row wants to write in it. */
async function add(list, row, field = '') {
  list.push(row);
  await nextTick();
  document.getElementById(row.key + field)?.focus();
}

function move(list, index, by) {
  list.splice(index + by, 0, list.splice(index, 1)[0]);
}

function close() {
  if (different(start.value, fieldsOf(draft.value)).length) leaving.value = true;
  else emit('close');
}

/** The notice leaves with its focus, so it goes back to the button that asked. */
async function stay() {
  leaving.value = false;
  await nextTick();
  cancel.value?.$el.focus();
}

function takeCurrent() {
  draft.value = toDraft(conflict.value);
  start.value = fieldsOf(draft.value);
  base.value = conflict.value.etag;
  conflict.value = null;
  leaving.value = false;
  error.value = '';
}

function changeFor(etag) {
  const fields = fieldsOf(draft.value);
  if (!props.requirement) return { mode: 'add', ...props.place, ...fields };
  // Only what this person changed travels, so the rest stays as whoever wrote it left it.
  const changed = different(start.value, fields);
  return { mode: 'update', code: props.requirement.id, if_match: etag, ...Object.fromEntries(changed.map((name) => [name, fields[name]])) };
}

async function submit(etag) {
  if (saving.value) return;
  saving.value = true;
  error.value = '';
  leaving.value = false;
  const changes = [changeFor(etag)];
  // Retrying the same write after a lost answer must not count as another one.
  const body = JSON.stringify(changes);
  if (attempt.body !== body) attempt = { body, id: globalThis.crypto.randomUUID() };
  try {
    emit('saved', await props.save({ request_id: attempt.id, changes }));
  } catch (failure) {
    const { message, code } = normalizeApiError(failure, 'No se pudo guardar el caso. Vuelve a intentarlo.');
    const changed = code === 'stale_case' ? await props.reload().catch(() => null) : null;
    if (changed) conflict.value = changed;
    else error.value = message;
    await nextTick();
    (changed ? conflictBox.value?.$el : errorLine.value)?.focus();
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
/* Each field grows with its text, up to a point. Where the browser cannot do it, the field scrolls. */
textarea { field-sizing: content; min-height: 2.5rem; max-height: 24rem; }
textarea[rows='2'] { min-height: 4rem; }
textarea[rows='3'] { min-height: 5.5rem; }
textarea[rows='4'] { min-height: 7rem; }
</style>
