import { isPanelPath } from '~/utils/panelPwa'

/**
 * The language to ask the API for: the one of the page the person is on, which is not always the browser's. The panel
 * speaks Spanish under any address.
 *
 * @returns {string} - 'es' or 'en'; empty when the address names none, and then the browser's stays.
 */
export function pageLanguage() {
  if (typeof window === 'undefined') return ''
  const { pathname = '' } = window.location
  if (isPanelPath(pathname)) return 'es'
  return pathname.match(/^\/(es-co|en-us)(?=\/|$)/)?.[1].slice(0, 2) || ''
}
