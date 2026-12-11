import { execFileSync } from 'node:child_process'
import { sign } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

const origin = process.env.QA_ROLE_ORIGIN
const fixture = JSON.parse(readFileSync(process.env.QA_GOOGLE_FIXTURE_FILE, 'utf8'))
const backend = fileURLToPath(new URL('../../backend/', import.meta.url))
const providerScript = 'https://accounts.google.com/gsi/client'
const endpoint = '/api/auth/panel/google-verify/'
const target = '/es-co/panel/documents?by=project'

function snapshot() {
  const raw = execFileSync(process.env.QA_ROLE_PYTHON, [
    'manage.py', 'qa_google_simulation', 'snapshot', '--settings=projectapp.settings_fake_data',
  ], { cwd: backend, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 30_000 })
  return JSON.parse(raw)
}

function credentialFor(actor, nonce, audience = fixture.client_id) {
  const now = Math.floor(Date.now() / 1000)
  const encode = (object) => Buffer.from(JSON.stringify(object), 'utf8').toString('base64url')
  const header = encode({ alg: 'RS256', typ: 'JWT', kid: fixture.key_id })
  const payload = encode({
    iss: 'https://accounts.google.com', aud: audience, exp: now + 120, iat: now,
    sub: actor.subject, email: actor.email, email_verified: true, hd: 'example.test', nonce,
  })
  const message = header + '.' + payload
  return message + '.' + sign('RSA-SHA256', Buffer.from(message), fixture.private_pem).toString('base64url')
}

const script = [
  'let configuration, credential;',
  'window.google = { accounts: { id: {',
  '  initialize(config) {',
  '    configuration = config;',
  '    credential = window.qaGoogleCredential(config.client_id, config.nonce);',
  '  },',
  '  renderButton(container) {',
  '    const button = document.createElement("button");',
  '    button.type = "button"; button.textContent = "Identidad Google simulada";',
  '    button.addEventListener("click", async () => configuration.callback({ credential: await credential }));',
  '    container.replaceChildren(button);',
  '  },',
  '} } };',
].join('\n')

async function googleForm(browser, variant, next = target, { wrongNonce = false, audience } = {}) {
  const context = await browser.newContext({ serviceWorkers: 'block' })
  try {
    await context.route('**/*', (route) =>
      new URL(route.request().url()).origin === origin ? route.continue() : route.abort())
    const page = await context.newPage()
    let credential
    await page.exposeBinding('qaGoogleCredential', (caller, clientId, nonce) => {
      if (caller.page !== page || caller.frame !== page.mainFrame()
          || new URL(caller.frame.url()).origin !== origin || clientId !== fixture.client_id || !nonce) {
        throw new Error('El doble corresponde a otro origen, cliente o contexto.')
      }
      credential = credentialFor(fixture.cases[variant], wrongNonce ? nonce + '-wrong' : nonce, audience)
      return credential
    })
    await page.route(providerScript, (route) =>
      route.fulfill({ contentType: 'text/javascript; charset=utf-8', body: script }))
    await page.goto(origin + '/es-co/panel/login?next=' + encodeURIComponent(next))
    const scope = page.getByTestId('alternative-login')
    const anonymous = await page.request.get(origin + '/api/qa-admission-actor/?surface=panel')
    expect((await anonymous.json()).authenticated).toBe(false)
    await scope.getByText('Google', { exact: true }).click()
    await scope.getByRole('button', { name: 'Continuar con Google' }).click()
    const provider = scope.getByRole('button', { name: 'Identidad Google simulada' })
    await expect(provider).toBeVisible()
    await expect.poll(() => typeof credential).toBe('string')
    return { context, page, scope, provider, credential }
  } catch (error) {
    await context.close()
    throw error
  }
}

for (const variant of ['staff', 'inactive', 'absent']) {
  test('Google simulation applies the normal account decision for ' + variant, async ({ browser }) => {
    const baseline = snapshot()
    const flow = await googleForm(browser, variant)
    try {
      const verification = flow.page.waitForResponse((response) =>
        new URL(response.url()).pathname === endpoint && response.request().method() === 'POST')
      await flow.provider.click()
      const response = await verification
      expect(response.status()).toBe(variant === 'staff' ? 200 : 403)
      if (variant === 'staff') {
        await flow.page.waitForURL((url) => url.origin === origin && url.pathname + url.search === target)
        expect((await (await flow.page.request.get(origin + '/api/qa-admission-actor/?surface=panel')).json()))
          .toMatchObject({ authenticated: true, actor: { id: fixture.cases.staff.id, role: 'admin', staff: true, superuser: false } })
        expect((await flow.page.request.get(origin + '/api/accounting/incomes/')).status()).toBe(403)
      } else {
        await expect(flow.scope.getByRole('alert')).toBeVisible()
        expect((await (await flow.page.request.get(origin + '/api/qa-admission-actor/?surface=panel')).json()))
          .toEqual({ authenticated: false })
      }
      const final = snapshot()
      expect(final.identity_digest).toBe(baseline.identity_digest)
      const loginDelta = final.google_panel_logins - baseline.google_panel_logins
      const staffLoginDelta = final.staff_google_panel_logins - baseline.staff_google_panel_logins
      expect([loginDelta, staffLoginDelta]).toEqual(variant === 'staff' ? [1, 1] : [0, 0])
      console.log(JSON.stringify({
        mode: fixture.mode, case: fixture.case_id, variant, origin, sha: baseline.sha,
        copy_id: fixture.identity.copy_id, seed: baseline.seed, anchor_date: baseline.anchor_date,
        http_status: response.status(), authenticated: variant === 'staff',
        users_delta: final.users - baseline.users, links_delta: final.links - baseline.links,
        google_panel_login_delta: loginDelta, staff_google_panel_login_delta: staffLoginDelta,
        functional_attempts: 0,
      }))
    } finally {
      await flow.context.close()
    }
  })
}

test('CSRF protects an unconsumed Google challenge with a valid nonce', async ({ browser }) => {
  const flow = await googleForm(browser, 'staff')
  try {
    const baseline = snapshot()
    expect(baseline.open_google_panel_challenges).toBe(1)
    const payload = { credential: flow.credential, next: target }
    const refused = await flow.page.request.post(origin + endpoint, {
      data: payload, headers: { Referer: origin + '/es-co/panel/login' },
    })
    expect(refused.status()).toBe(403)
    expect(refused.headers()['content-type']).toContain('text/html')
    expect((await refused.text()).includes('CSRF token missing.')).toBe(true)
    const anonymous = await flow.page.request.get(origin + '/api/qa-admission-actor/?surface=panel')
    expect(await anonymous.json()).toEqual({ authenticated: false })
    expect(snapshot()).toEqual(baseline)

    const verification = flow.page.waitForResponse((response) => new URL(response.url()).pathname === endpoint)
    await flow.provider.click()
    const verified = await verification
    expect(verified.status()).toBe(200)
    expect(verified.request().postDataJSON().credential === flow.credential).toBe(true)
    await flow.page.waitForURL((url) => url.origin === origin && url.pathname + url.search === target)
    const signedIn = await flow.page.request.get(origin + '/api/qa-admission-actor/?surface=panel')
    expect(await signedIn.json()).toMatchObject({ authenticated: true, actor: { id: fixture.cases.staff.id } })
    const consumed = snapshot()
    expect(consumed.open_google_panel_challenges).toBe(0)
    expect(consumed.staff_google_panel_logins - baseline.staff_google_panel_logins).toBe(1)

    const config = await flow.page.request.get(origin + '/api/auth/config/')
    const { csrf_token: token } = await config.json()
    const replay = await flow.page.request.post(origin + endpoint, {
      data: payload, headers: { 'X-CSRFToken': token, Referer: origin + target },
    })
    expect(replay.status()).toBe(403)
    expect((await replay.json()).detail).toContain('Vuelve a iniciar')
    expect(snapshot()).toEqual(consumed)
    console.log(JSON.stringify({
      mode: fixture.mode, case: fixture.case_id, variant: 'csrf_valid_nonce', sha: baseline.sha,
      origin, without_csrf: refused.status(), with_csrf: verified.status(), replay: replay.status(),
      challenge_delta_on_denial: 0, challenge_delta_on_success: -1, functional_attempts: 0,
    }))
  } finally {
    await flow.context.close()
  }
})

test('an incorrect Google nonce consumes the challenge without admitting the identity', async ({ browser }) => {
  const flow = await googleForm(browser, 'staff', target, { wrongNonce: true })
  try {
    const payload = { credential: flow.credential, next: target }
    const verification = flow.page.waitForResponse((response) => new URL(response.url()).pathname === endpoint)
    await flow.provider.click()
    const wrongNonce = await verification
    expect(wrongNonce.status()).toBe(403)
    expect((await wrongNonce.json()).detail).toContain('No pudimos iniciar sesión')
    const headers = await wrongNonce.request().allHeaders()
    const replay = await flow.page.request.post(origin + endpoint, {
      data: payload, headers: { 'X-CSRFToken': headers['x-csrftoken'], Referer: origin + '/es-co/panel/login' },
    })
    expect(replay.status()).toBe(403)
    expect((await replay.json()).detail).toContain('Vuelve a iniciar')
    expect((await (await flow.page.request.get(origin + '/api/qa-admission-actor/?surface=panel')).json()))
      .toEqual({ authenticated: false })
  } finally {
    await flow.context.close()
  }
})

test('the ordinary Google verifier rejects a credential with a foreign audience', async ({ browser }) => {
  const baseline = snapshot()
  const flow = await googleForm(browser, 'staff', target, { audience: 'foreign-qa-client.invalid' })
  try {
    const verified = flow.page.waitForResponse((response) => new URL(response.url()).pathname === endpoint)
    await flow.provider.click()
    const response = await verified
    expect(response.status()).toBe(403)
    expect((await response.json()).detail).toContain('No pudimos verificar la cuenta de Google')
    const identity = await flow.page.request.get(origin + '/api/qa-admission-actor/?surface=panel')
    expect(await identity.json()).toEqual({ authenticated: false })
    expect(snapshot()).toEqual(baseline)
  } finally {
    await flow.context.close()
  }
})

test('Google simulation falls back to an internal destination for a foreign next', async ({ browser }) => {
  const flow = await googleForm(browser, 'staff', 'https://example.test/foreign')
  try {
    const verification = flow.page.waitForResponse((response) => new URL(response.url()).pathname === endpoint)
    const navigation = flow.page.waitForRequest((request) => {
      const url = new URL(request.url())
      return request.isNavigationRequest() && request.frame() === flow.page.mainFrame()
        && url.origin === origin && /^\/(?:es-co\/|en-us\/)?panel\/?$/.test(url.pathname)
    })
    await flow.provider.click()
    expect((await verification).status()).toBe(200)
    const destination = new URL((await navigation).url())
    expect(destination.origin).toBe(origin)
    expect(destination.search).toBe('')
  } finally {
    await flow.context.close()
  }
})
