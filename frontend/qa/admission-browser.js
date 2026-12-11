const prefix = '/__qa/admission'
const probeText = 'ProjectApp QA preflight\n'
const authModes = new Set(['login', 'register', 'recover'])
const supportedCapabilities = ['file_select', 'download']
const referencePattern = /^[a-z0-9][a-z0-9._:-]{0,95}$/i
const roleSurfaces = ['panel', 'platform']

export function buildAssignment(fixture, { attempt, browser, capabilities = [] }) {
  return {
    schema_version: 1,
    case_id: fixture.case,
    attempt_id: attempt,
    origin: fixture.origin,
    route: fixture.route,
    copy_id: fixture.copy.id,
    expected_sha: fixture.copy.sha,
    access_mode: fixture.mode,
    surface: fixture.surface,
    actor: {
      id: fixture.actor.id, role: fixture.actor.role,
      staff: fixture.permissions.panel_login, superuser: fixture.permissions.company_accounting,
    },
    scope: fixture.scope,
    expires_at: fixture.expires_at,
    browser_ref: browser,
    capabilities: [...new Set(capabilities)],
  }
}

function expectedRoute(assignment) {
  const target = new URL(assignment.route, assignment.origin)
  const path = target.pathname.replace(/^\/(?:es-co|en-us)(?=\/)/, '')
  if (target.origin !== assignment.origin || target.hash
      || !(path === '/' + assignment.surface || path.startsWith('/' + assignment.surface + '/'))) {
    throw new Error('La ruta de la asignación no pertenece a la superficie prevista.')
  }
  return target
}

export function verifyAssignment(assignment) {
  if (assignment?.schema_version !== 1 || !referencePattern.test(assignment.case_id ?? '')
      || !referencePattern.test(assignment.attempt_id ?? '') || !referencePattern.test(assignment.browser_ref ?? '')
      || !roleSurfaces.includes(assignment.surface)
      || (assignment.access_mode !== 'prepare' && !authModes.has(assignment.access_mode))
      || !/^[a-f0-9]{40}$/.test(assignment.expected_sha) || !/^[a-f0-9]{64}$/.test(assignment.copy_id)
      || !Number.isInteger(assignment.expires_at) || !Number.isInteger(assignment.actor?.id)
      || !referencePattern.test(assignment.actor?.role ?? '') || !assignment.scope
      || Array.isArray(assignment.scope) || typeof assignment.scope !== 'object'
      || !Object.entries(assignment.scope).every(([key, value]) =>
        ['project_id', 'workspace_id', 'client_user_id', 'client_profile_id'].includes(key)
        && (value === null || Number.isSafeInteger(value) && value > 0))
      || !Array.isArray(assignment.capabilities)
      || !assignment.capabilities.every((capability) => supportedCapabilities.includes(capability))) {
    throw new Error('La asignación de admisión no es válida.')
  }
  return expectedRoute(assignment)
}

function sameRoute(actual, target) {
  const normalize = (value) => value.replace(/\/$/, '')
  const hasLocale = /^\/(?:es-co|en-us)(?=\/)/.test(target.pathname)
  const actualPath = hasLocale ? actual.pathname : actual.pathname.replace(/^\/(?:es-co|en-us)(?=\/)/, '')
  return actual.origin === target.origin && normalize(actualPath) === normalize(target.pathname)
    && actual.search === target.search
}

async function probe(path, options = {}) {
  try {
    const response = await fetch(path, {
      ...options, redirect: 'error', cache: 'no-store', signal: AbortSignal.timeout(5000),
    })
    if (!response.ok) return { http_error: response.status }
    return response.headers.get('content-type')?.includes('application/json') ? await response.json() : null
  } catch {
    return null
  }
}

function runtimeMatches(marker, source, assignment) {
  return marker?.schema_version === 1 && marker.component === source
    && marker.origin === assignment.origin && marker.copy_id === assignment.copy_id
    && /^[a-f0-9]{32}$/.test(marker.launch_id) && /^[a-f0-9]{32}$/.test(marker.instance_id)
    && /^[a-f0-9-]{36}$/.test(marker.boot_id) && referencePattern.test(marker.runtime)
}

function matchingActor(assignment, state) {
  if (assignment.access_mode !== 'prepare') return state?.authenticated === false
  const actor = state?.actor
  const expected = assignment.actor
  return state?.authenticated === true && actor?.id === expected.id && actor.role === expected.role
    && (assignment.surface !== 'panel' || actor.staff === expected.staff && actor.superuser === expected.superuser)
    && Object.entries(assignment.scope).every(([key, value]) => state.scope?.[key] === value)
}

function browserInstance(caseWindow) {
  const key = 'projectapp.qa.admission.browser'
  let instance = caseWindow.sessionStorage.getItem(key)
  if (!instance) {
    instance = crypto.randomUUID()
    caseWindow.sessionStorage.setItem(key, instance)
  }
  return instance
}

export async function inspectAdmission(assignment, caseWindow, fileEvidence = {}) {
  const target = verifyAssignment(assignment)
  const receipt = {
    schema_version: 1,
    case_id: assignment.case_id,
    attempt_id: assignment.attempt_id,
    copy_id: assignment.copy_id,
    origin: assignment.origin,
    expected_sha: assignment.expected_sha,
    access_mode: assignment.access_mode,
    browser_ref: assignment.browser_ref,
    source: 'navegador',
    expected_actor: { id: assignment.actor.id, role: assignment.actor.role },
    expected_scope: assignment.scope,
    required_capabilities: assignment.capabilities,
    observed: {},
    phase: 'preflight',
  }
  const finish = (reason, statuses) => ({
    ...receipt, observed_at_utc: new Date().toISOString(),
    status: reason ? 'BLOQUEADO' : 'ADMITIDO',
    ...(reason ? { reason } : {}), ...(statuses ? { capabilities: statuses } : {}),
  })

  if (location.origin !== assignment.origin) return finish('otro_origen')
  if (Date.now() >= assignment.expires_at * 1000) return finish('referencia_vencida')
  try {
    if (!caseWindow || caseWindow.closed || !sameRoute(new URL(caseWindow.location.href), target)) {
      return finish('vista_del_caso_no_acreditada')
    }
    receipt.observed.browser_instance = browserInstance(caseWindow)
    receipt.observed.route = target.pathname
  } catch {
    return finish('navegador_o_vista_ajena')
  }

  const query = new URLSearchParams({ surface: assignment.surface })
  if (assignment.scope.project_id) query.set('project_id', assignment.scope.project_id)
  const access = assignment.surface === 'platform' ? localStorage.getItem('platform_access_token') : null
  const headers = access ? { Authorization: 'Bearer ' + access } : undefined
  const [nuxt, api, copy, active, backendVersion] = await Promise.all([
    probe(prefix + '/identity'),
    probe('/api/qa-admission-runtime/'),
    probe('/api/qa-role-context/'),
    probe('/api/qa-admission-actor/?' + query, { headers }),
    probe('/api/version/'),
  ])
  receipt.observed.frontend_sha = /^[a-f0-9]{40}$/.test(nuxt?.sha) ? nuxt.sha : 'N/D'
  receipt.observed.api_sha = /^[a-f0-9]{40}$/.test(backendVersion?.commit) ? backendVersion.commit : 'N/D'
  if (!nuxt || nuxt.http_error) return finish('nuxt_sin_respuesta_verificable')
  if ([api, copy, backendVersion].some((value) => !value || value.http_error)) return finish('django_sin_respuesta_verificable')
  if (Date.now() >= assignment.expires_at * 1000) return finish('referencia_vencida')
  if (!runtimeMatches(nuxt, 'nuxt', assignment) || !runtimeMatches(api, 'django', assignment)
      || copy.id !== assignment.copy_id) return finish('copia_o_proxy_ajenos')
  receipt.observed.frontend_instance = nuxt.instance_id
  receipt.observed.api_instance = api.instance_id
  receipt.observed.launch_id = api.launch_id
  receipt.observed.boot_id = api.boot_id
  receipt.observed.runtime = api.runtime
  if (api.boot_id !== nuxt.boot_id || api.launch_id !== nuxt.launch_id || api.runtime !== nuxt.runtime
      || api.api_origin !== nuxt.api_origin) return finish('arranque_distinto')
  if (nuxt.sha !== assignment.expected_sha) return finish('sha_nuxt_distinto')
  try {
    const servedPage = caseWindow.__projectappQaAdmission
    if (servedPage?.sha !== nuxt.sha || servedPage.instance_id !== nuxt.instance_id
        || servedPage.launch_id !== nuxt.launch_id) return finish('pagina_nuxt_de_otro_arranque')
  } catch {
    return finish('navegador_o_vista_ajena')
  }
  if (backendVersion.schema_version !== 1 || backendVersion.project !== 'projectapp'
      || api.sha !== assignment.expected_sha || backendVersion.commit !== assignment.expected_sha
      || copy.sha !== assignment.expected_sha) return finish('sha_django_distinto')
  if ([401, 403].includes(active?.http_error)) return finish('actor_o_ambito_distinto')
  if (!active || active.http_error) return finish('identidad_sin_respuesta_verificable')
  try {
    if (!sameRoute(new URL(caseWindow.location.href), target)
        || browserInstance(caseWindow) !== receipt.observed.browser_instance) return finish('navegador_o_vista_ajena')
  } catch {
    return finish('navegador_o_vista_ajena')
  }
  receipt.observed.authenticated = active.authenticated === true
  if (!matchingActor(assignment, active)) return finish('actor_o_ambito_distinto')
  if (active.authenticated) {
    receipt.observed.actor = { id: active.actor.id, role: active.actor.role }
    receipt.observed.scope = assignment.scope
  }
  const statuses = Object.fromEntries(assignment.capabilities.map((capability) =>
    [capability, fileEvidence[capability] === true ? 'COMPROBADO' : 'PENDIENTE']))
  if (Object.values(statuses).includes('PENDIENTE')) return finish('capacidad_del_navegador_pendiente', statuses)
  return finish(undefined, statuses)
}

function wirePage() {
  const assignmentInput = document.querySelector('#qa-assignment')
  if (!assignmentInput) return
  const output = document.querySelector('#qa-result')
  const fileState = document.querySelector('#qa-file-state')
  const download = document.querySelector('#qa-download')
  const downloadText = probeText + crypto.randomUUID() + '\n'
  download.href = URL.createObjectURL(new Blob([downloadText], { type: 'text/plain' }))
  let caseWindow
  let fileEvidence = {}
  let fileSequence = 0
  const assignment = () => JSON.parse(assignmentInput.value)

  document.querySelector('#qa-file').addEventListener('change', async (event) => {
    const sequence = ++fileSequence
    fileEvidence = {}
    fileState.textContent = 'Comprobando archivo…'
    const file = event.target.files[0]
    const content = file && file.size <= 256 ? await file.text().catch(() => '') : ''
    if (sequence !== fileSequence) return
    fileEvidence = { file_select: content === probeText || content === downloadText, download: content === downloadText }
    fileState.textContent = fileEvidence.download ? 'Descarga y selección verificadas.'
      : fileEvidence.file_select ? 'Selección verificada.' : 'Usa el archivo de prueba de esta preparación.'
  })

  document.querySelector('#qa-open-case').addEventListener('click', () => {
    try {
      const input = assignment()
      const target = verifyAssignment(input)
      if (target.origin !== location.origin || Date.now() >= input.expires_at * 1000) {
        throw new Error('La asignación pertenece a otro origen o venció.')
      }
      caseWindow = window.open(target.href, 'qa-' + input.attempt_id)
      output.textContent = caseWindow ? 'Vista del caso abierta.' : 'El navegador bloqueó la apertura de la vista.'
    } catch (error) {
      output.textContent = error instanceof SyntaxError ? 'Pega una asignación válida.' : error.message
    }
  })

  document.querySelector('#qa-check').addEventListener('click', async () => {
    output.textContent = 'Comprobando…'
    try {
      output.textContent = JSON.stringify(await inspectAdmission(assignment(), caseWindow, fileEvidence), null, 2)
    } catch {
      output.textContent = 'La asignación o la precondición del navegador es inválida.'
    }
  })
}

if (typeof document !== 'undefined') wirePage()
