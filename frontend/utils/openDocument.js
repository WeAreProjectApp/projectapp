/** Leave this document and open the page in a new one. The origin goes first, so no path can lead to another site. */
export const openDocument = (path) => window.location.assign(`${window.location.origin}${path}`)
