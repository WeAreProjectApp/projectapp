/** In a long form, Enter in a field of one row would send it half written. Only its button does. */
export function keepWriting(event) {
  if (event.target.tagName === 'INPUT') event.preventDefault();
}
