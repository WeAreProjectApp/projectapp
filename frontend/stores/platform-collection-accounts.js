import { defineStore } from 'pinia'
import { usePlatformApi } from '~/composables/usePlatformApi'
import { downloadBlob, filenameFromDisposition } from '~/utils/downloadFile'
import { normalizeBlobApiError } from '~/stores/services/normalize_api_error'

export const usePlatformCollectionAccountsStore = defineStore('platformCollectionAccounts', {
  state: () => ({
    accounts: [],
    currentAccount: null,
    isLoading: false,
    isUpdating: false,
    error: '',
  }),

  actions: {
    async fetchList(params = {}) {
      this.isLoading = true
      this.error = ''
      try {
        const { get } = usePlatformApi()
        const response = await get('collection-accounts/', { params })
        this.accounts = response.data
        return { success: true }
      } catch (error) {
        const message =
          error.response?.data?.detail || 'Could not load collection accounts.'
        this.error = message
        return { success: false, message }
      /* c8 ignore next 3 */
      } finally {
        this.isLoading = false
      }
    },

    async fetchByProject(projectId, deliverableId = null) {
      this.isLoading = true
      this.error = ''
      try {
        const { get } = usePlatformApi()
        const params = deliverableId ? { deliverable_id: deliverableId } : {}
        const response = await get(`projects/${projectId}/collection-accounts/`, { params })
        this.accounts = response.data
        return { success: true }
      } catch (error) {
        const message =
          error.response?.data?.detail || 'Could not load collection accounts for this project.'
        this.error = message
        return { success: false, message }
      /* c8 ignore next 3 */
      } finally {
        this.isLoading = false
      }
    },

    async fetchDetail(id) {
      this.isLoading = true
      this.error = ''
      try {
        const { get } = usePlatformApi()
        const response = await get(`collection-accounts/${id}/`)
        this.currentAccount = response.data
        return { success: true }
      } catch (error) {
        const message = error.response?.data?.detail || 'Could not load document.'
        this.error = message
        return { success: false, message }
      /* c8 ignore next 3 */
      } finally {
        this.isLoading = false
      }
    },

    async create(payload) {
      this.isUpdating = true
      this.error = ''
      try {
        const { post } = usePlatformApi()
        const response = await post('collection-accounts/', payload)
        this.currentAccount = response.data
        return { success: true, data: response.data }
      } catch (error) {
        const message = error.response?.data?.detail || error.response?.data || 'Could not create.'
        this.error = typeof message === 'string' ? message : 'Could not create.'
        return { success: false, errors: error.response?.data }
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false
      }
    },

    async update(id, payload) {
      this.isUpdating = true
      this.error = ''
      try {
        const { patch } = usePlatformApi()
        const response = await patch(`collection-accounts/${id}/`, payload)
        this.currentAccount = response.data
        return { success: true, data: response.data }
      } catch (error) {
        const message = error.response?.data?.detail || 'Could not update.'
        this.error = message
        return { success: false, errors: error.response?.data }
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false
      }
    },

    async issue(id) {
      this.isUpdating = true
      this.error = ''
      try {
        const { post } = usePlatformApi()
        const response = await post(`collection-accounts/${id}/issue/`)
        this.currentAccount = response.data
        return { success: true, data: response.data }
      } catch (error) {
        const message = error.response?.data?.detail || 'Could not issue document.'
        this.error = message
        return { success: false, message }
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false
      }
    },

    /**
     * The backend names the file after the consecutivo; prefer that over any
     * caller-supplied title so the client saves the same PA-XXXX-001.pdf the
     * panel and the email attachment produce.
     */
    async downloadPdf(id, publicNumber = '') {
      try {
        const { get } = usePlatformApi()
        const response = await get(`collection-accounts/${id}/pdf/`, {
          responseType: 'blob',
        })
        const filename =
          filenameFromDisposition(response.headers?.['content-disposition'])
          || `${publicNumber || `cuenta-de-cobro-${id}`}.pdf`
        downloadBlob(
          new Blob([response.data], { type: 'application/pdf' }),
          filename,
        )
        return { success: true }
      } catch (error) {
        // `responseType: 'blob'` also applies to the error body, so the
        // backend's `detail` is unreadable until the blob is parsed.
        const { message } = await normalizeBlobApiError(error, 'PDF download failed.')
        return { success: false, message }
      }
    },
  },
})
