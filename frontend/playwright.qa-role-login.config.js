import { defineConfig, devices } from '@playwright/test'

const origin = new URL(process.env.QA_ROLE_ORIGIN)
const apiPort = Number(process.env.QA_ROLE_API_PORT)
const api = 'http://127.0.0.1:' + apiPort
const python = "'" + process.env.QA_ROLE_PYTHON.replaceAll("'", "'\\''") + "'"
const googleSimulation = process.env.QA_GOOGLE_SIMULATION === '1'
const backend = googleSimulation
  ? 'qa_google_simulation serve --listen 127.0.0.1:' + apiPort
  : 'runserver 127.0.0.1:' + apiPort + ' --noreload'

export default defineConfig({
  testDir: './qa',
  testMatch: googleSimulation ? 'google-simulation.spec.js' : ['role-login.spec.js', 'admission.spec.js'],
  timeout: 180_000,
  expect: { timeout: 30_000 },
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: { ...devices['Desktop Chrome'], trace: 'off', video: 'off', screenshot: 'off' },
  webServer: [
    {
      command: 'cd ../backend && ' + python + ' manage.py ' + backend + ' --settings=projectapp.settings_fake_data',
      url: api + '/api/qa-role-context/',
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --strictPort --port ' + origin.port,
      url: new URL('/api/qa-role-context/', origin).href,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DJANGO_DEV_TARGET: api, NUXT_PUBLIC_RECAPTCHA_ENABLED: 'false',
        NUXT_DEVTOOLS_ENABLED: 'false',
      },
    },
  ],
})
