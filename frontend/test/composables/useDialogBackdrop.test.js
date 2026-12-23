import { mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import { useDialogBackdrop } from '../../composables/useDialogBackdrop'

const Dialog = defineComponent({
  setup() {
    const open = ref(true)
    return { open, backdrop: useDialogBackdrop(() => { open.value = false }) }
  },
  template: `
    <button @click="open = true">Abrir</button>
    <div v-if="open" data-testid="backdrop" v-on="backdrop">
      <form><textarea /><select><option>a</option><option>b</option></select></form>
    </div>
  `,
})

const backdrop = (wrapper) => wrapper.find('[data-testid="backdrop"]')

describe('useDialogBackdrop', () => {
  // Falla si un clic afuera borra lo que un cliente estaba escribiendo o eligiendo.
  it.each([
    ['typed', 'textarea', 'La página no carga'],
    ['chosen', 'select', 'b'],
  ])('keeps the dialog open when something was %s', async (_label, field, value) => {
    const wrapper = mount(Dialog)
    await wrapper.get(field).setValue(value)

    await backdrop(wrapper).trigger('click')

    expect(wrapper.get(field).element.value).toBe(value)
  })

  // Falla si un clic afuera pierde un archivo soltado con el ratón, que no avisa como uno elegido.
  it('keeps the dialog open when a file was dropped in it', async () => {
    const wrapper = mount(Dialog)
    await wrapper.get('form').trigger('drop')

    await backdrop(wrapper).trigger('click')

    expect(backdrop(wrapper).exists()).toBe(true)
  })

  // Falla si una ventana sin tocar deja de cerrarse así, o si un clic adentro la cierra.
  it('closes an untouched dialog only with a click beside it', async () => {
    const wrapper = mount(Dialog)

    await wrapper.get('form').trigger('click')
    expect(backdrop(wrapper).exists()).toBe(true)

    await backdrop(wrapper).trigger('click')
    expect(backdrop(wrapper).exists()).toBe(false)
  })

  // Falla si lo escrito la vez anterior deja trabada la ventana que se vuelve a abrir.
  it('starts over when the dialog opens again', async () => {
    const wrapper = mount(Dialog)
    await wrapper.get('textarea').setValue('Algo')
    wrapper.vm.open = false
    await wrapper.vm.$nextTick()
    await wrapper.get('button').trigger('click')

    await backdrop(wrapper).trigger('click')

    expect(backdrop(wrapper).exists()).toBe(false)
  })
})
