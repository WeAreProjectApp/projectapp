import spanish from '../../locales/platformDataModel/es'
import english from '../../locales/platformDataModel/en'

/** Every text as `path: the data it carries`, such as `upload.rejected: {number} {field} {reason}`. */
const textsOf = (messages, path = '') => Object.entries(messages).flatMap(([key, value]) => (
  typeof value === 'string'
    ? `${path}${key}: ${(value.match(/\{\w+\}/g) || []).join(' ')}`
    : textsOf(value, `${path}${key}.`)
))

describe('texts of the data model screen', () => {
  // Bug caught: a text written in one language only shows its key in the other, or loses the entity it is about.
  it('has every text, with the same data, in both languages', () => {
    expect(textsOf(english)).toEqual(textsOf(spanish))
  })
})
