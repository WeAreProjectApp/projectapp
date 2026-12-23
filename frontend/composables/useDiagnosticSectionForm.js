import { reactive, watch } from 'vue';

/**
 * Local copy of a diagnostic section's form.
 *
 * It reports each edit once and takes what the section editor sends, except the
 * echo of its own report. `copy` makes new lists, so without comparing the
 * contents each side would answer the other forever.
 *
 * @param {Object} props the form's props, with `modelValue`
 * @param {Function} emit the form's emit
 * @param {Function} copy returns the fields with lists and objects of their own
 */
export function useDiagnosticSectionForm(props, emit, copy) {
  const contentOf = (value) => JSON.stringify(copy(value));

  const form = reactive(copy(props.modelValue));
  // The content both sides already have.
  let shared = contentOf(form);

  // Not deep: the rows are the editor's own objects, and an edit inside one of
  // them belongs to the watcher below.
  watch(() => props.modelValue, (next) => {
    if (contentOf(next) === shared) return;
    const incoming = copy(next);
    // What the new content does not bring goes away too: a restored section has
    // no format for its fields, and keeping the old one would save it again.
    Object.keys(form).forEach((key) => { if (!(key in incoming)) delete form[key]; });
    Object.assign(form, incoming);
    shared = contentOf(form);
  });

  watch(form, () => {
    const content = contentOf(form);
    if (content === shared) return;
    shared = content;
    emit('update:modelValue', copy(form));
  }, { deep: true });

  return form;
}
