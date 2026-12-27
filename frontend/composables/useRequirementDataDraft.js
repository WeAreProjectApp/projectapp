import { computed, ref } from 'vue'

let rows = 0

/** A draft of the test data of one level. A password is never here: only whether there is one. */
export function useRequirementDataDraft(entries) {
  function row({ id = null, label = '', value = '', has_password = false } = {}, apart = false) {
    rows += 1
    return { key: `datum-${rows}`, id, label, value, has_password, apart, password: null, withoutPassword: false }
  }
  const toDraft = list => list.map((entry, index) => row(entry, index > 0 && entry.group !== list[index - 1].group))
  const draft = ref(toDraft(entries))
  /** What the server receives, with the data that are read together in the same group. */
  const payload = computed(() => {
    let group = 1
    return draft.value.map((entry, index) => {
      if (index && entry.apart) group += 1
      return {
        ...(entry.id ? { id: entry.id } : {}), group, label: entry.label, value: entry.value,
        ...(entry.withoutPassword ? { password: '' } : entry.password ? { password: entry.password } : {}),
      }
    })
  })
  return { draft, payload, row, toDraft }
}
