import { defineStore } from 'pinia'
import { usePlatformApi } from '~/composables/usePlatformApi'
import { normalizeApiError } from '~/stores/services/normalize_api_error'

/**
 * Why the server rejected an upload. A model can have dozens of entities, so it says which one.
 * Only what the server answered: the page writes the sentence, in its language.
 */
function uploadFailure(error) {
  // The server keys each refused entity by its position in the file: `{ 1: { name: ['…'] } }`.
  // A refusal of the whole list comes under `non_field_errors`, which is no position.
  const [index, entity] = Object.entries(error.response?.data?.entities || {})
    .find(([key, reasons]) => Number(key) >= 0 && typeof reasons === 'object' && Object.keys(reasons || {}).length) || []
  if (!entity) return { message: normalizeApiError(error, '').message }
  const [field, reasons] = Object.entries(entity)[0]
  return { number: Number(index) + 1, field, message: [].concat(reasons).join(' ') }
}

export const usePlatformDataModelStore = defineStore('platformDataModel', {
  state: () => ({
    entities: [],
    projectId: null,
    isLoading: false,
    isUploading: false,
    loadFailed: false,
    error: '',
  }),

  getters: {
    entityCount: (state) => state.entities.length,
  },

  actions: {
    async fetchEntities(projectId) {
      this.isLoading = true
      this.loadFailed = false
      this.error = ''
      this.projectId = projectId
      try {
        const { get } = usePlatformApi()
        const response = await get(`projects/${projectId}/data-model-entities/`)
        // Another project was opened while this one loaded: its answer does not belong there.
        if (this.projectId !== projectId) return { success: false, stale: true }
        this.entities = response.data
        return { success: true }
      } catch (error) {
        if (this.projectId !== projectId) return { success: false, stale: true }
        // The reason of the server, when it gives one. Without it, the page puts its own.
        this.error = error.response?.data?.detail || ''
        this.loadFailed = true
        return { success: false, message: this.error }
      /* c8 ignore next 3 */
      } finally {
        if (this.projectId === projectId) this.isLoading = false
      }
    },

    async uploadEntities(projectId, payload) {
      const openProject = this.projectId
      this.isUploading = true
      this.error = ''
      try {
        const { post } = usePlatformApi()
        const response = await post(`projects/${projectId}/data-model-entities/`, payload)
        if (this.projectId === openProject) this.entities = response.data
        return { success: true }
      } catch (error) {
        // Not in `error`: that one replaces the whole page, with the model that was being uploaded.
        return { success: false, ...uploadFailure(error), errors: error.response?.data }
      /* c8 ignore next 3 */
      } finally {
        this.isUploading = false
      }
    },

    async fetchTemplate(projectId) {
      try {
        const { get } = usePlatformApi()
        const response = await get(`projects/${projectId}/data-model-entities/template/`)
        return { success: true, data: response.data }
      } catch (error) {
        return { success: false }
      }
    },
  },
})
