const prefix = '/__qa/admission'
const probeText = 'ProjectApp QA preflight\n'
const authModes = new Set(['login', 'register', 'recover'])
const supportedCapabilities = ['file_select', 'download']
const referencePattern = /^[a-z0-9][a-z0-9._:-]{0,95}$/i
const roleSurfaces = ['panel', 'platform']

const instancePattern = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
let nativeBrowserInstance

export function browserProof() {
  return globalThis.__projectappQaBrowserInstance ?? (nativeBrowserInstance ??= crypto.randomUUID())
}

function sortKeys(value) {
  if (Array.isArray(value)) return value.map(sortKeys)
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, sortKeys(value[key])]))
  }
  return value
}

function hex(bytes) {
  return Array.from(bytes, (value) => value.toString(16).padStart(2, '0')).join('')
}

async function hashBytes(bytes) {
  return hex(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)))
}

function assignmentDigest(assignment) {
  return hashBytes(new TextEncoder().encode(JSON.stringify(sortKeys(assignment))))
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
      || !instancePattern.test(assignment.browser_instance ?? '')
      || !roleSurfaces.includes(assignment.surface)
      || (assignment.access_mode !== 'prepare' && !authModes.has(assignment.access_mode))
      || (assignment.prepare_session !== undefined
        && (assignment.prepare_session !== true || assignment.access_mode !== 'prepare' || assignment.surface !== 'platform'))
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
  const permissionKeys = ['panel_login', 'company_accounting', ...(assignment.scope.project_id ? ['evaluate_requests'] : [])]
  if (!assignment.permissions || Object.keys(assignment.permissions).length !== permissionKeys.length
      || !permissionKeys.every((key) => typeof assignment.permissions[key] === 'boolean')) {
    throw new Error('La asignación no contiene los permisos efectivos de la receta.')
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
    const data = response.headers.get('content-type')?.includes('application/json')
      ? await response.json().catch(() => null)
      : null
    if (!response.ok) return {
      http_error: response.status,
      ...(response.status === 403 && data?.matched === false ? { matched: false } : {}),
    }
    return data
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
    expected_permissions: assignment.permissions,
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
  const titular = browserProof()
  receipt.observed.browser_instance = titular
  if (titular !== assignment.browser_instance) return finish('navegador_titular_distinto')
  let viewInstance
  try {
    if (!caseWindow || caseWindow.closed || (caseWindow !== window && caseWindow.opener !== window)
        || !sameRoute(new URL(caseWindow.location.href), target)) {
      return finish('vista_del_caso_no_acreditada')
    }
    viewInstance = browserInstance(caseWindow)
    receipt.observed.route = target.pathname
  } catch {
    return finish('navegador_o_vista_ajena')
  }

  const query = new URLSearchParams({ surface: assignment.surface })
  if (assignment.scope.project_id) query.set('project_id', assignment.scope.project_id)
  const access = assignment.surface === 'platform' ? localStorage.getItem('platform_access_token') : null
  const headers = access ? { Authorization: 'Bearer ' + access } : undefined
  const binding = new URLSearchParams({
    case: assignment.case_id, attempt: assignment.attempt_id, browser_instance: titular,
    assignment_sha256: await assignmentDigest(assignment),
  })
  const [nuxt, api, copy, active, backendVersion, privateBinding] = await Promise.all([
    probe(prefix + '/identity'),
    probe('/api/qa-admission-runtime/'),
    probe('/api/qa-role-context/'),
    probe('/api/qa-admission-actor/?' + query, { headers }),
    probe('/api/version/'),
    probe('/api/qa-admission-binding/?' + binding),
  ])
  receipt.observed.frontend_sha = /^[a-f0-9]{40}$/.test(nuxt?.sha) ? nuxt.sha : 'N/D'
  receipt.observed.api_sha = /^[a-f0-9]{40}$/.test(backendVersion?.commit) ? backendVersion.commit : 'N/D'
  const nuxtMatches = runtimeMatches(nuxt, 'nuxt', assignment)
  const apiMatches = runtimeMatches(api, 'django', assignment)
  if (nuxtMatches) receipt.observed.frontend_instance = nuxt.instance_id
  if (apiMatches) receipt.observed.api_instance = api.instance_id
  const verifiedRuntime = apiMatches ? api : nuxtMatches ? nuxt : null
  if (verifiedRuntime) {
    receipt.observed.launch_id = verifiedRuntime.launch_id
    receipt.observed.boot_id = verifiedRuntime.boot_id
    receipt.observed.runtime = verifiedRuntime.runtime
  }
  if (!nuxt || nuxt.http_error) return finish('nuxt_sin_respuesta_verificable')
  if ([api, copy, backendVersion].some((value) => !value || value.http_error)) return finish('django_sin_respuesta_verificable')
  if (Date.now() >= assignment.expires_at * 1000) return finish('referencia_vencida')
  if (!nuxtMatches || !apiMatches || copy.id !== assignment.copy_id) return finish('copia_o_proxy_ajenos')
  if (privateBinding?.matched === false) return finish('asignacion_privada_no_acreditada')
  if (privateBinding?.matched !== true || privateBinding.http_error) return finish('vinculo_privado_sin_respuesta_verificable')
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
        || browserInstance(caseWindow) !== viewInstance) return finish('navegador_o_vista_ajena')
  } catch {
    return finish('navegador_o_vista_ajena')
  }
  receipt.observed.authenticated = active.authenticated === true
  if (!matchingActor(assignment, active)) return finish('actor_o_ambito_distinto')
  if (active.authenticated) {
    receipt.observed.actor = { id: active.actor.id, role: active.actor.role }
    receipt.observed.scope = assignment.scope
    receipt.observed.permissions = Object.fromEntries(Object.keys(assignment.permissions).map((key) => [key, active.permissions?.[key]]))
    if (Object.entries(assignment.permissions).some(([key, value]) => active.permissions?.[key] !== value)) {
      return finish('permiso_del_guion_distinto')
    }
  }
  const statuses = Object.fromEntries(assignment.capabilities.map((capability) =>
    [capability, fileEvidence[capability] === true ? 'COMPROBADO' : 'PENDIENTE']))
  if (Object.values(statuses).includes('PENDIENTE')) return finish('capacidad_del_navegador_pendiente', statuses)
  return finish(undefined, statuses)
}

async function waitForPlatformPreparation(page, entry, expiresAt) {
  const deadline = Math.min(expiresAt * 1000, Date.now() + 90000)
  while (!page.closed && Date.now() < deadline) {
    if (sameRoute(new URL(page.location.href), entry) && typeof page.__projectappQaPreparePlatformSession === 'function') {
      return page.__projectappQaPreparePlatformSession
    }
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
  throw new Error('La vista ordinaria de ingreso no quedó disponible en la pestaña titular.')
}

function wirePage() {
  const assignmentInput = document.querySelector('#qa-assignment')
  if (!assignmentInput) return
  const output = document.querySelector('#qa-result')
  document.querySelector('#qa-browser-instance').textContent = browserProof()
  const proofOutput = document.querySelector('#qa-prepare-proof')
  const prepareButton = document.querySelector('#qa-prepare-session')
  const openButton = document.querySelector('#qa-open-case')
  const proofBytes = crypto.getRandomValues(new Uint8Array(32))
  let prepareProof = hex(proofBytes)
  hashBytes(proofBytes).then((digest) => { proofOutput.textContent = digest })
  const fileState = document.querySelector('#qa-file-state')
  const download = document.querySelector('#qa-download')
  const selector = document.querySelector('#qa-file')
  let active
  let artifact
  let fileEvidence = {}
  let sequence = 0
  const assignment = () => JSON.parse(assignmentInput.value)
  const assignmentKey = (input) => JSON.stringify([
    input.case_id, input.attempt_id, input.copy_id, input.origin, input.expected_sha, input.route,
    input.access_mode, input.surface, input.browser_ref, input.browser_instance, input.expires_at,
    input.actor, input.scope, input.permissions, input.capabilities,
  ])

  function resetArtifacts(context) {
    sequence++
    fileEvidence = {}
    selector.value = ''
    selector.disabled = !context
    fileState.textContent = ''
    if (artifact) URL.revokeObjectURL(artifact.url)
    if (!context) {
      artifact = undefined
      download.removeAttribute('href')
      return
    }
    const text = probeText + crypto.randomUUID() + '\n'
    artifact = { context, text, url: URL.createObjectURL(new Blob([text], { type: 'text/plain' })) }
    download.href = artifact.url
  }

  function clearAssignment() {
    active = undefined
    resetArtifacts()
    output.textContent = ''
  }

  function currentArtifact() {
    try {
      const input = assignment()
      const caseWindow = active?.caseWindow
      if (active?.key === assignmentKey(input) && caseWindow && !caseWindow.closed
          && Date.now() < input.expires_at * 1000
          && sameRoute(new URL(caseWindow.location.href), verifyAssignment(input))) {
        const nuxt = caseWindow.__projectappQaAdmission
        if (nuxt?.instance_id) {
          const context = browserInstance(caseWindow) + ':' + nuxt.instance_id
          if (artifact?.context !== context) resetArtifacts(context)
          return artifact
        }
      }
    } catch {
      // The case tab is not available in this browser context.
    }
    if (artifact) resetArtifacts()
    return undefined
  }

  resetArtifacts()
  assignmentInput.addEventListener('input', () => {
    clearAssignment()
    try {
      const input = assignment()
      prepareButton.hidden = !prepareProof || input.prepare_session !== true
    } catch {
      prepareButton.hidden = true
    }
  })
  download.addEventListener('click', (event) => {
    if (!currentArtifact()) event.preventDefault()
  })

  selector.addEventListener('change', async (event) => {
    const file = event.target.files[0]
    const proof = currentArtifact()
    if (!proof) return
    const started = ++sequence
    fileEvidence = {}
    fileState.textContent = 'Comprobando archivo…'
    const content = file && file.size <= 256 ? await file.text().catch(() => '') : ''
    if (started !== sequence || currentArtifact() !== proof) return
    fileEvidence = { file_select: content === probeText || content === proof.text, download: content === proof.text }
    fileState.textContent = fileEvidence.download ? 'Descarga y selección verificadas.'
      : fileEvidence.file_select ? 'Selección verificada.' : 'Usa el archivo de prueba de este intento.'
  })

  prepareButton.addEventListener('click', async () => {
    let caseWindow
    prepareButton.disabled = true
    openButton.disabled = true
    assignmentInput.disabled = true
    output.textContent = 'Preparando sesión en la vista del caso…'
    try {
      const input = assignment()
      const target = verifyAssignment(input)
      if (!prepareProof || !input.prepare_session || input.browser_instance !== browserProof()
          || target.origin !== location.origin || Date.now() >= input.expires_at * 1000) {
        throw new Error('La preparación no corresponde a esta pestaña o ya venció.')
      }
      const key = assignmentKey(input)
      const locale = /^\/(es-co|en-us)\//.exec(target.pathname)?.[1] ?? 'es-co'
      const login = new URL('/' + locale + '/platform/login', target.origin)
      login.searchParams.set('redirect', input.route)
      caseWindow = window.open(login.href, 'qa-prepare-' + input.case_id + '-' + input.attempt_id)
      if (!caseWindow) throw new Error('El navegador bloqueó la apertura del ingreso.')
      const prepare = await waitForPlatformPreparation(caseWindow, login, input.expires_at)
      const nuxt = await probe(prefix + '/identity')
      const page = caseWindow.__projectappQaAdmission
      if (!runtimeMatches(nuxt, 'nuxt', input) || nuxt.sha !== input.expected_sha
          || page?.sha !== nuxt.sha || page.instance_id !== nuxt.instance_id || page.launch_id !== nuxt.launch_id) {
        throw new Error('La vista de ingreso no pertenece al arranque asignado.')
      }
      const authorization = {
        case: input.case_id, attempt: input.attempt_id, instance: input.browser_instance,
        digest: await assignmentDigest(input), proof: prepareProof, launch_id: nuxt.launch_id,
      }
      if (!await prepare(authorization, input.actor)) {
        throw new Error('La sesión preparada fue rechazada. Conserva el vínculo y solicita una nueva preparación si aplica.')
      }
      prepareProof = ''
      proofBytes.fill(0)
      prepareButton.hidden = true
      clearAssignment()
      active = { key, caseWindow }
      selector.disabled = false
      download.href = '#'
      caseWindow.location.replace(target.href)
      output.textContent = 'Sesión preparada. Comprueba la admisión en la vista del caso.'
    } catch (error) {
      caseWindow?.close()
      output.textContent = error instanceof SyntaxError ? 'Pega una asignación válida.' : error.message
    } finally {
      prepareButton.disabled = false
      openButton.disabled = false
      assignmentInput.disabled = false
    }
  })

  openButton.addEventListener('click', () => {
    try {
      const input = assignment()
      const target = verifyAssignment(input)
      if (input.browser_instance !== browserProof()) throw new Error('La asignación pertenece a otro navegador titular.')
      if (target.origin !== location.origin || Date.now() >= input.expires_at * 1000) {
        throw new Error('La asignación pertenece a otro origen o venció.')
      }
      const key = assignmentKey(input)
      if (active?.key === key && currentArtifact()) {
        active.caseWindow.focus()
        output.textContent = 'Vista del caso abierta.'
        return
      }
      clearAssignment()
      const caseWindow = window.open(target.href, 'qa-' + input.case_id + '-' + input.attempt_id)
      if (caseWindow) {
        active = { key, caseWindow }
        selector.disabled = false
        download.href = '#'
      }
      output.textContent = caseWindow ? 'Vista del caso abierta.' : 'El navegador bloqueó la apertura de la vista.'
    } catch (error) {
      clearAssignment()
      output.textContent = error instanceof SyntaxError ? 'Pega una asignación válida.' : error.message
    }
  })

  document.querySelector('#qa-check').addEventListener('click', async () => {
    output.textContent = 'Comprobando…'
    try {
      const before = currentArtifact()
      const started = sequence
      const result = await inspectAdmission(assignment(), active?.caseWindow, fileEvidence)
      if (started !== sequence) return
      if (currentArtifact() !== before) {
        output.textContent = 'Cambió el contexto del navegador. Repite la comprobación.'
        return
      }
      output.textContent = JSON.stringify(result, null, 2)
    } catch {
      output.textContent = 'La asignación o la precondición del navegador es inválida.'
    }
  })
}

if (typeof document !== 'undefined') wirePage()
