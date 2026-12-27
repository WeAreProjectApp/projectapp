/**
 * Takes somebody to a part of the page, also with the keyboard. A page that arrives is drawn apart until the previous
 * one has left: there, nothing scrolls or takes the focus.
 */
export async function bringIntoView(element) {
  while (element?.isConnected === false) await new Promise(requestAnimationFrame)
  element?.scrollIntoView({ block: 'start' })
  element?.focus({ preventScroll: true })
}
