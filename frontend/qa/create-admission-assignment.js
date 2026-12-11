import { parseArgs } from 'node:util'
import { buildAssignment, verifyAssignment } from './admission-browser.js'
import { roleFixture, RoleSessionError } from './role-login-session.js'

const options = Object.fromEntries([
  'expected-sha', 'case', 'actor', 'origin', 'route', 'mode', 'project-id', 'workspace-id', 'attempt', 'browser',
].map((key) => [key, { type: 'string' }]))
options.require = { type: 'string', multiple: true, default: [] }

try {
  const { values } = parseArgs({ options })
  const { attempt, browser, require: capabilities, ...reference } = values
  reference.mode ??= 'prepare'
  const assignment = buildAssignment(roleFixture('resolve', reference), { attempt, browser, capabilities })
  verifyAssignment(assignment)
  console.log(JSON.stringify(assignment))
} catch (error) {
  console.error(error instanceof RoleSessionError ? error.message : 'La referencia o las opciones de admisión son inválidas.')
  process.exitCode = 1
}
