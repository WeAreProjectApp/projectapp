/**
 * Copy a text that is still on its way.
 *
 * Safari only lets a page write to the clipboard inside the click, and waiting for the
 * server loses it. There the clipboard receives the promise. Browsers that do not take
 * one get the text when it arrives.
 */
export async function copyPending(pending) {
  if (typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
    const blob = pending.then(text => new Blob([text], { type: 'text/plain' }))
    try {
      await navigator.clipboard.write([new ClipboardItem({ 'text/plain': blob })])
      return
    } catch {
      // Without the text there is nothing to try again: this await repeats that error.
      await pending
    }
  }
  await navigator.clipboard.writeText(await pending)
}
