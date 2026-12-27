/**
 * Listeners for the backdrop of a dialog that draws its own instead of using
 * BaseModal. A click beside the dialog closes it, unless something was typed,
 * chosen or dropped in it: then only its own buttons do.
 *
 * @param {Function} close leaves the dialog
 * @returns {Object} listeners, to put on the backdrop with v-on
 */
export function useDialogBackdrop(close) {
  // The backdrop with something typed inside. Every opening draws a new one, so
  // it starts clean by itself.
  let edited = null
  const keep = (event) => { edited = event.currentTarget }

  return {
    input: keep,
    change: keep,
    drop: keep,
    click(event) {
      if (event.target === event.currentTarget && event.currentTarget !== edited) close()
    },
  }
}
