/**
 * The warranty is a promise to the client: the site says the same term as the contract and the proposal, one year.
 */
import en from '../../locales/landingApps/en'
import es from '../../locales/landingApps/es'

const answers = (messages) => {
  const found = []
  const walk = (node) => {
    if (Array.isArray(node)) node.forEach(walk)
    else if (node && typeof node === 'object') {
      if (typeof node.q === 'string' && typeof node.a === 'string') found.push(node.a)
      Object.values(node).forEach(walk)
    }
  }
  walk(messages)
  return found
}

describe('warranty on the apps page', () => {
  it.each([
    ['Spanish', es, /garantía de/i, 'garantía de 1 año'],
    ['English', en, /-(?:day|year) warranty/i, '1-year warranty'],
  ])('is one year in %s', (_language, messages, mentions, term) => {
    // Bug caught: a visitor reads a term that the contract does not have.
    const warranties = answers(messages).filter((answer) => mentions.test(answer))

    expect(warranties).toHaveLength(1)
    expect(warranties[0]).toContain(term)
  })
})
