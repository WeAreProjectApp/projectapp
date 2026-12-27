import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { compileTemplate, parse } from 'vue/compiler-sfc'

const filename = resolve(__dirname, '../../app.vue')

/** The page shell as the server gets it once it is built. */
function builtShell() {
  const { descriptor } = parse(readFileSync(filename, 'utf8'), { filename })
  const { code, errors } = compileTemplate({
    source: descriptor.template.content, filename, id: 'shell', ssr: true, ssrCssVars: [],
  })
  expect(errors).toEqual([])
  return code
}

// Quien navega sin JavaScript recibe el marco de las etiquetas. Un `style` fijo sale del armado como una
// expresión en medio de la etiqueta; así, lo que se publica no se puede leer entero sin ejecutarlo.
it('writes the tag manager frame whole, closed to the eye and with nothing left to compute', () => {
  const frames = builtShell().match(/<iframe[\s\S]*?<\/iframe>/g)
  expect(frames).toEqual([
    '<iframe src="https://www.googletagmanager.com/ns.html?id=GTM-564CMQCG" height="0" width="0" class="hidden"></iframe>',
  ])
})
