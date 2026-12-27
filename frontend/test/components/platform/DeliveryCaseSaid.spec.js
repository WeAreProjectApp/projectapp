import { mount } from '@vue/test-utils'
import DeliveryCaseSaid from '~/components/platform/delivery/DeliveryCaseSaid.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const said = (decision, message = '') => ({ decision, message, version: 1, by: 'Nora Díaz', at: '2026-12-20T15:00:00Z', is_external: false })
const wrote = (message, created_at) => ({ id: message, message, created_at })
let wrapper
function render(props) {
  global.useI18n = () => outlineI18n()
  wrapper = mount(DeliveryCaseSaid, { props: { again: true, ...props } })
}
const words = () => wrapper.findAll('blockquote').map(block => block.findAll('p')[1].text())
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Un caso que vuelve sin decir por qué obliga a adivinar qué hay que mirar.
it('says why a requirement came back', () => {
  render({ answer: said('objected', 'Falta el plazo.'), messages: [wrote('Un mensaje de antes.', '2026-12-01T10:00:00Z'), wrote('Ya dice tres días.', '2026-12-21T10:00:00Z')] })
  expect(wrapper.get('h6').text()).toBe('Lo que dijiste la última vez')
  expect(words()).toEqual(['Falta el plazo.', 'Ya dice tres días.'])
  expect(wrapper.text()).toContain('Ya puedes probarlo otra vez.')
})

// Al cliente le llega un aviso de cada mensaje: si no estuviera en el caso, no lo encontraría en ningún sitio.
it('shows what the team wrote before he answers', () => {
  render({ messages: [wrote('Pruébalo con la cuenta de Ana.', '2026-12-21T10:00:00Z')] })
  expect(wrapper.get('h6').text()).toBe('El equipo te escribió')
  expect(words()).toEqual(['Pruébalo con la cuenta de Ana.'])
})

// La versión nueva ya dice cuándo se aprobó la anterior.
it('does not repeat an approval that is in review again', () => {
  render({ answer: said('approved') })
  expect(wrapper.find('section').exists()).toBe(false)
})
