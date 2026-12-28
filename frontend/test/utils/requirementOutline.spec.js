import { datum, leftApart, library } from '../helpers/requirementOutline'
import {
  dataGroups, inheritedLevels, isPasswordName, kindOf, localName, losesAsterisks, placeOf, takesCases, upperLevels, visibleDimension,
} from '~/utils/requirementOutline'

const shown = (options, axis = 'roles') => visibleDimension(library(), axis, options)
const cases = view => view.nodes.map(node => [node.key, node.requirements.map(row => row.id), node.references.map(row => row.id)])

// Un nombre repetido se dice una vez, y una cuenta no se mezcla con la siguiente.
it('groups data by account with one name for consecutive values', () => {
  const groups = dataGroups([
    datum('a', 'Cuenta', 'Ana'), datum('b', 'Cuenta', 'Leo'), datum('c', 'Dónde', 'Sala'), datum('d', 'Cuenta', 'Nora', { group: 2 }),
  ])
  expect(groups.map(group => group.rows.map(row => [row.label, row.entries.map(entry => entry.id)]))).toEqual([
    [['Cuenta', ['a', 'b']], ['Dónde', ['c']]], [['Cuenta', ['d']]],
  ])
})

it('keeps notes without a name apart', () => {
  const [group] = dataGroups([datum('a', '', 'Una nota'), datum('b', '', 'Otra nota')])
  expect(group.rows).toHaveLength(2)
})

it.each([['ana@example.test', 'email'], ['https://a.example.test/x', 'link'], ['LIB-2026', 'code'], ['ana@casa', 'code']])(
  'reads %s as %s', (text, kind) => expect(kindOf(text)).toBe(kind),
)

it.each([['Contraseña', true], [' clave ', true], ['Password', true], ['Recuperar la contraseña', false]])(
  'tells whether %s names a password', (label, expected) => expect(isPasswordName(label)).toBe(expected),
)

// Un asterisco suelto se lee como cursiva y desaparece. Entre comillas invertidas, en negrilla o como viñeta, no.
it.each([
  ['Clave*2026*x', true], ['`Clave*2026*x`', false], ['**Sala:** Infantil', false], ['* Uno\n* Dos', false],
  ['**Sala:** a*b', true], ['Ana Ruiz', false],
])('tells whether %s loses its asterisks', (value, expected) => expect(losesAsterisks(value)).toBe(expected))

it('names a category in the language of the page', () => {
  const [axis] = library().dimensions
  expect([localName(axis, 'en-us'), localName(axis, 'es-co')]).toEqual(['Profiles', 'Roles'])
})

// Un caso nuevo sólo empieza donde el servidor lo deja clasificar.
it.each([
  ['a group', { key: 'roles' }, { key: 'lector' }, true],
  ['the cases without a group', { key: 'roles' }, { key: null }, false],
  ['a group of an archived category', { key: 'roles', archived: true }, { key: 'lector' }, false],
  ['an archived group', { key: 'roles' }, { key: 'lector', archived: true }, false],
  ['what a previous client left', { key: 'cliente-anterior-2' }, { key: 'nivel-1' }, false],
])('tells whether %s takes a new case', (_name, axis, node, expected) => expect(takesCases(axis, node)).toBe(expected))

// Lo que el cliente no ve sólo se lista si el caso ya lo usa, para poder quitarlo.
it('lists of an internal category only what the requirement already uses', () => {
  const outline = library()
  outline.dimensions.push(leftApart(datum('a1', 'Cuenta', 'La de antes'), datum('a2', 'Sala', 'Norte')))
  const listed = levels => levels.map(level => [level.name, level.entries.map(entry => entry.id), Boolean(level.hidden)])
  expect(listed(upperLevels(outline))).toEqual([['Datos generales', ['g1'], false], ['Roles › Lector', ['r1'], false]])
  expect(listed(upperLevels(outline, ['a1'])).at(-1)).toEqual(['Cliente anterior 1: Nora Díaz, hasta el 27/12/2026 › Roles: Lector', ['a1'], true])
})

// Lo heredado se lista del nivel más cercano al general, sin repetir la categoría.
it('lists the levels above a requirement from the closest one', () => {
  const outline = library()
  outline.dimensions[0].test_data = [datum('x', 'Ingreso', 'Con correo')]
  const levels = inheritedLevels(outline.requirements[1], outline.dimensions, outline.general)
  expect(levels.map(level => level.id)).toEqual(['roles/lector', 'roles', 'general'])
})

it('shows every place of a dimension in its order', () => {
  expect(cases(shown())).toEqual([
    ['lector', ['REQ-001', 'REQ-002'], []], ['bibliotecario', [], ['REQ-002']], [null, ['REQ-003'], []],
  ])
})

it('falls back to the first dimension', () => {
  expect(shown({}, 'desconocida').key).toBe('roles')
})

// La búsqueda ignora tildes, pide todas las palabras y encuentra también los datos.
it.each([
  ['devolucion', [[null, ['REQ-003'], []]]], ['ruiz ana', [['lector', ['REQ-001'], []]]],
  ['ana@example.test', [['lector', ['REQ-001'], []]]], ['prestamo', [['lector', ['REQ-002'], []], ['bibliotecario', [], ['REQ-002']]]],
])('finds %s', (search, expected) => expect(cases(shown({ search }))).toEqual(expected))

it('finds a datum of a level although no requirement repeats it', () => {
  const view = shown({ search: 'leo@example.test' })
  expect(view.nodes.map(node => [node.key, node.dataFound, node.shown])).toEqual([['lector', true, 0]])
})

it('finds a general datum', () => {
  expect(shown({ search: 'biblioteca.example' }).generalFound).toBe(true)
})

it('keeps only the chosen phase', () => {
  const view = shown({ phase: 13 })
  expect([cases(view), view.shown]).toEqual([[[null, ['REQ-003'], []]], 1])
})

it('finds where a requirement is whole', () => {
  const [axis] = library().dimensions
  expect([placeOf(axis, '12-REQ-002').key, placeOf(axis, '12-REQ-999')]).toEqual(['lector', null])
})
