import { scrollsSideways } from '../../utils/scrollsSideways'

/** jsdom has no layout, so each box says how much of it is on screen. */
function box({ overflowX = 'visible', onScreen = 300, whole = 300 } = {}) {
  const element = document.createElement('div')
  element.style.overflowX = overflowX
  Object.defineProperty(element, 'clientWidth', { value: onScreen })
  Object.defineProperty(element, 'scrollWidth', { value: whole })
  return element
}

/** Puts each box inside the previous one and returns the innermost. */
function nest(...boxes) {
  boxes.reduce((outer, inner) => { outer.append(inner); return inner })
  return boxes.at(-1)
}

describe('scrollsSideways', () => {
  // Falla si arrastrar una celda de una tabla ancha se toma por un cambio de sección.
  it('finds the wide table around a cell', () => {
    expect(scrollsSideways(nest(box({ overflowX: 'auto', whole: 640 }), box(), box()))).toBe(true)
  })

  // Falla si una tabla que entra en la pantalla deja de permitir el cambio de sección.
  it('ignores a table that fits, even with a pixel of rounding', () => {
    expect(scrollsSideways(nest(box({ overflowX: 'auto', whole: 301 }), box()))).toBe(false)
  })

  // Falla si un adorno que se sale y no se puede arrastrar bloquea el gesto.
  it('ignores content that is cut off and cannot be scrolled', () => {
    expect(scrollsSideways(nest(box({ overflowX: 'hidden', whole: 640 }), box()))).toBe(false)
  })

  // Falla si mira más afuera de la zona de lectura.
  it('stops at the limit', () => {
    const limit = box({ overflowX: 'auto', whole: 640 })
    const cell = nest(limit, box())

    expect(scrollsSideways(cell, limit)).toBe(false)
  })
})
