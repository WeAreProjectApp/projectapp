import { defineStore } from 'pinia'
import { usePlatformApi } from '~/composables/usePlatformApi'
import { downloadBlob, filenameFromDisposition } from '~/utils/downloadFile'
import { normalizeBlobApiError } from '~/stores/services/normalize_api_error'

export const usePlatformCollectionAccountsStore = defineStore('platformCollectionAccounts', {
  actions: {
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
