import { defineStore } from 'pinia'
import { get_request, patch_request } from './services/request_http'
import { normalizeApiError } from './services/normalize_api_error'

export const useHostingControlsStore = defineStore('hosting_controls', {
  state: () => ({ records: [], selected: null, events: [], page: 1, pages: 1, loading: false, opening: false, saving: false, searchSerial: 0, selectionSerial: 0, error: '', conflict: false }),
  actions: {
    /** Answers whether `records` holds what this search found, and not the list of another one. */
    async search(search = '', page = 1, projectId = '') {
      this.loading = true
      const serial = ++this.searchSerial
      try {
        const query = new URLSearchParams({ search, page: String(page) })
        if (projectId) query.set('project_id', String(projectId))
        const { data } = await get_request(`hosting-controls/?${query}`)
        if (serial !== this.searchSerial) return false
        this.records = data.results
        this.page = data.page
        this.pages = data.pages
        this.error = ''
        return true
      } catch {
        if (serial === this.searchSerial) this.error = 'No se pudo consultar el inventario de producción.'
        return false
      } finally { if (serial === this.searchSerial) this.loading = false }
    },
    async select(id) {
      const serial = ++this.selectionSerial
      // Another production leaves the screen at once: its switches must not stay within
      // reach while this one loads, nor take its place if it cannot be read.
      if (this.selected?.id !== id) this.$patch({ selected: null, events: [], error: '', conflict: false })
      this.opening = true
      try {
        const { data } = await get_request(`hosting-controls/${id}/`)
        if (serial !== this.selectionSerial) return data
        this.selected = data
        this.events = []
        this.error = ''
        this.conflict = false
        try { await this.history() } catch {
          if (serial === this.selectionSerial) this.error = 'Producción consultada; no se pudo cargar su historial.'
        }
        return data
      } catch {
        if (serial === this.selectionSerial) this.error = 'No se pudo abrir el control de hosting.'
        return null
      } finally { if (serial === this.selectionSerial) this.opening = false }
    },
    /** What a visit leaves behind belongs to its project: the next one starts empty. A save under way still ends. */
    close() {
      this.searchSerial += 1
      this.selectionSerial += 1
      this.$patch({ records: [], selected: null, events: [], page: 1, pages: 1, loading: false, opening: false, error: '', conflict: false })
    },
    async refresh() {
      if (!this.selected) return
      const id = this.selected.id
      const { data } = await get_request(`hosting-controls/${id}/`)
      if (this.selected?.id === id && data.version >= this.selected.version) this.selected = data
    },
    async history() {
      if (!this.selected) return
      const id = this.selected.id
      const { data } = await get_request(`hosting-controls/${id}/events/`)
      if (this.selected?.id === id) this.events = data.results
    },
    async save(kind, payload) {
      if (this.saving || !this.selected) return false
      const { id } = this.selected
      // By the time it answers, the page may be gone or open for another project.
      const isOpen = () => this.selected?.id === id
      this.saving = true
      this.error = ''
      this.conflict = false
      try {
        const { data } = await patch_request(`hosting-controls/${id}/${kind}/`, payload)
        if (!isOpen()) return true
        this.selected = data
        try { await this.history() } catch { if (isOpen()) this.error = 'Cambio guardado; no se pudo actualizar el historial.' }
        return true
      } catch (error) {
        if (!isOpen()) return false
        this.conflict = error.response?.status === 409
        this.error = this.conflict ? 'Otra edición cambió la configuración. Recarga para revisar; tu borrador se conserva.' : normalizeApiError(error, 'No se pudo guardar el cambio.').message
        return false
      } finally { this.saving = false }
    },
  },
})
