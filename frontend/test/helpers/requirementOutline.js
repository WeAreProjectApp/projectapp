/** An invented library, as the server describes its discovery, and the real Spanish texts. */
import { ref } from 'vue'
import deliveryEn from '../../locales/platformDelivery/en'
import deliveryEs from '../../locales/platformDelivery/es'
import helpEn from '../../locales/platformHelp/en'
import helpEs from '../../locales/platformHelp/es'
import en from '../../locales/requirementOutline/en'
import es from '../../locales/requirementOutline/es'

export function outlineI18n(language = 'es-co') {
  const messages = language === 'es-co' ? { requirementOutline: es, platformHelp: helpEs, platformDelivery: deliveryEs }
    : { requirementOutline: en, platformHelp: helpEn, platformDelivery: deliveryEn }
  function t(key, named = {}, plural = named.n) {
    const text = key.split('.').reduce((node, part) => node?.[part], messages) ?? key
    const forms = text.split(' | ')
    const index = forms.length === 3 ? Math.min(plural, 2) : plural === 1 ? 0 : 1
    return (forms.length === 1 ? text : forms[index]).replace(/\{(\w+)\}/g, (_match, name) => named[name] ?? '')
  }
  return { t, locale: ref(language) }
}

export const datum = (id, label, value, extra = {}) => ({ id, group: 1, label, value, has_password: false, ...extra })

export const requirement = (id, title, extra = {}) => ({
  key: `12-${id}`, id, proposal_id: 12, title, description: `Descripción de ${title}.`, expected_result: 'Queda listo.',
  roles: [{ name: 'Lector', actions: '- Buscar\n- Filtrar', visibility: 'Los libros' }], workflows: [], categories: [],
  test_data: [], overridden: [], uses: [], delivery: null, missing: [], etag: `e-${id}`, internal_notes: '', module: '', module_place: 'MÓDULO 1 · Catálogo', priority: '', scope: '', verification: '', ...extra,
})

/** A datum of an upper level that a requirement points to, as the server sends it inside the requirement. */
export const used = (entry, category = null, subcategory = null, name = '') => ({
  ...entry, from: { category, subcategory, ...(name ? { name, name_es: '', name_en: '' } : {}) },
})

const names = (key, name, nameEn = '') => ({ key, name, name_es: '', name_en: nameEn })
const reader = { category: 'roles', subcategory: 'lector' }
const librarian = { category: 'roles', subcategory: 'bibliotecario' }

export function library(extra = {}) {
  const requirements = [
    requirement('REQ-001', 'Buscar un libro', { categories: [reader], test_data: [datum('d1', 'Cuenta', 'Ana Ruiz · `ana@example.test`')] }),
    requirement('REQ-002', 'Reservar un libro', {
      categories: [reader, librarian], overridden: ['g1'],
      workflows: [{ trigger: 'El lector pulsa «Reservar».', note: '', steps: ['Se comprueba el **préstamo**.', 'Se guarda su lugar.'] }],
    }),
    requirement('REQ-003', 'Recibir una devolución', { proposal_id: 13, key: '13-REQ-003' }),
  ]
  return {
    count: 3, general: [datum('g1', 'Dirección', 'https://biblioteca.example.test')], requirements,
    phases: [{ proposal_id: 12, title: 'Biblioteca', order: 1, count: 2, end_place: 'MÓDULO 2 · Devoluciones' }, { proposal_id: 13, title: 'Préstamos', order: 2, count: 1, end_place: '' }],
    dimensions: [
      { ...names('roles', 'Roles', 'Profiles'), client_visible: true, count: 3, test_data: [], subcategories: [
        { ...names('lector', 'Lector', 'Reader'), count: 2, test_data: [datum('r1', 'Cuenta', '`leo@example.test`', { has_password: true })],
          requirements: ['12-REQ-001', '12-REQ-002'], references: [] },
        { ...names('bibliotecario', 'Bibliotecario'), count: 1, test_data: [], requirements: [], references: ['12-REQ-002'] },
        { ...names(null, null), count: 1, test_data: [], requirements: ['13-REQ-003'], references: [] },
      ] },
      { ...names('modulos', 'Módulos'), client_visible: false, count: 3, test_data: [], subcategories: [
        { ...names('catalogo', 'Catálogo'), count: 3, test_data: [], requirements: ['12-REQ-001', '12-REQ-002', '13-REQ-003'], references: [] },
      ] },
    ],
    test_data_etag: 'v1', notices: [], previous_version: [], shared_catalog: false, text_locked: false,
    project: { id: 5, name: 'Biblioteca del Parque' },
    client_visibility: { reason: null, client_reads_project: false, general: 0, levels: [], published: [] },
    ...extra,
  }
}

/** What a previous client of the project left, as the team reads it: one group for each level that had data. */
export const leftApart = (...entries) => ({
  ...names('cliente-anterior-1', 'Cliente anterior 1: Nora Díaz, hasta el 27/12/2026'), client_visible: false, archived: true, count: 3, test_data: [],
  subcategories: [{ ...names('nivel-1', 'Roles: Lector'), count: 0, test_data: entries, requirements: [], references: [] }],
})

/** Nothing is classified yet: a single list with every requirement. */
export const singleList = keys => ({
  ...names(null, null), count: keys.length, test_data: [],
  subcategories: [{ ...names(null, null), count: keys.length, test_data: [], requirements: keys, references: [] }],
})
