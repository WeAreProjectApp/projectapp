/**
 * Tell whether a finger on `element` drags something sideways, such as a table
 * wider than the screen: `element` itself, or anything around it up to `limit`.
 */
export function scrollsSideways(element, limit = null) {
  for (let node = element; node && node !== limit; node = node.parentElement) {
    // One pixel of difference is rounding, not hidden content.
    const hidden = node.scrollWidth - node.clientWidth > 1;
    if (hidden && ['auto', 'scroll'].includes(getComputedStyle(node).overflowX)) return true;
  }
  return false;
}
