/**
 * E2E tests for platform hosting subscription flow.
 *
 * @flow:platform-hosting-subscription
 * Covers: hosting plan selection (client), subscription activation, payment via mocked Wompi,
 *         Netflix-style active state, admin read-only view.
 *         Wompi payment endpoints are mocked — no real transactions.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PLATFORM_HOSTING_SUBSCRIPTION } from '../helpers/flow-tags.js';
import { textContrast } from '../helpers/text-contrast.js';
import {
  setPlatformAuth,
  mockPlatformAdmin,
  mockPlatformClient,
} from '../helpers/platform-auth.js';

const mockProject = {
  id: 1, name: 'E-commerce Platform', status: 'active', progress: 33,
  client_id: 9002, client_name: 'Client E2E', client_email: 'client@e2e-test.com',
  client_company: 'ACME Corp', proposal_id: 1, proposal_title: 'Propuesta E-commerce',
  start_date: '2025-01-01', estimated_end_date: '2025-06-30',
  hosting_start_date: '2025-04-01',
  hosting_tiers: [
    { frequency: 'nine_month', months: 9, label: 'Cada 9 meses', badge: 'Máximo descuento', discount_percent: 40, base_monthly: 250000, effective_monthly: 150000, billing_amount: 1350000, currency: 'COP' },
    { frequency: 'semiannual', months: 6, label: 'Semestral', badge: '20% dcto', discount_percent: 20, base_monthly: 250000, effective_monthly: 200000, billing_amount: 1200000, currency: 'COP' },
    { frequency: 'quarterly', months: 3, label: 'Trimestral', badge: '10% dcto', discount_percent: 10, base_monthly: 250000, effective_monthly: 225000, billing_amount: 675000, currency: 'COP' },
  ],
  payment_milestones: [],
  has_subscription: false,
};

// Use dynamic dates so the subscriptionUpToDate getter works regardless of when tests run
function futureDate(daysFromNow) {
  const d = new Date(); d.setDate(d.getDate() + daysFromNow);
  return d.toISOString().split('T')[0];
}
function pastDate(daysAgo) {
  const d = new Date(); d.setDate(d.getDate() - daysAgo);
  return d.toISOString().split('T')[0];
}

const mockSubscription = {
  id: 1, plan: 'quarterly', plan_display: 'Trimestral',
  base_monthly_amount: '250000.00', discount_percent: 10,
  effective_monthly_amount: '225000.00', billing_amount: '675000.00',
  status: 'active', status_display: 'Activa',
  start_date: pastDate(30), next_billing_date: futureDate(60),
  project_id: 1, project_name: 'E-commerce Platform',
  payments: [
    {
      id: 1, amount: '675000.00', description: 'Hosting Trimestral',
      billing_period_start: pastDate(30), billing_period_end: futureDate(60),
      due_date: pastDate(30), status: 'paid', paid_at: pastDate(30) + 'T12:00:00Z',
      wompi_payment_link_url: null, project_id: 1, project_name: 'E-commerce Platform',
    },
  ],
  created_at: pastDate(30) + 'T10:00:00Z', updated_at: pastDate(30) + 'T10:00:00Z',
};

// The hosting payments page builds its plan breakdown from project phases
// (GET projects/:id/phases/). Each phase carries its own hosting_tiers.
const mockPhases = [
  {
    id: 11, order: 1, hosting_start_date: pastDate(60), hosting_activated_at: pastDate(30) + 'T10:00:00Z',
    proposal: { id: 1, title: 'Fase 1 — Sitio base' },
    hosting_tiers: [
      { frequency: 'quarterly', months: 3, label: 'Trimestral', discount_percent: 10, base_monthly: 250000, monthly_equivalent: 225000, billing_amount: 675000 },
      { frequency: 'semiannual', months: 6, label: 'Semestral', discount_percent: 20, base_monthly: 250000, monthly_equivalent: 200000, billing_amount: 1200000 },
      { frequency: 'nine_month', months: 9, label: 'Cada 9 meses', discount_percent: 40, base_monthly: 250000, monthly_equivalent: 150000, billing_amount: 1350000 },
    ],
  },
];

// A phase whose proposal is in USD: the server sends its currency and no plan.
const mockPhaseInDollars = {
  id: 12, order: 2, hosting_start_date: pastDate(60), hosting_activated_at: null,
  proposal: { id: 2, title: 'Portal de clientes' },
  hosting_currency: 'USD', hosting_tiers: [],
};

const meResponse = (user) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(user) });

function setupMocksNoSubscription(page, { user, phases = mockPhases }) {
  return mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/1/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProject) };
    }
    if (apiPath === 'accounts/projects/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject]) };
    }
    if (apiPath === 'accounts/hosting/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject]) };
    }
    if (apiPath === 'accounts/projects/1/phases/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(phases) };
    }
    if (apiPath === 'accounts/projects/1/subscription/' && method === 'GET') {
      return { status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'No hay suscripción.' }) };
    }
    if (apiPath === 'accounts/projects/1/subscription/' && method === 'POST') {
      return { status: 201, contentType: 'application/json', body: JSON.stringify(mockSubscription) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

function setupMocksWithSubscription(page, {
  user, phases = mockPhases, subscription = mockSubscription, planRejection = null,
}) {
  return mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath === 'accounts/projects/1/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...mockProject, has_subscription: true }) };
    }
    if (apiPath === 'accounts/projects/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([{ ...mockProject, has_subscription: true }]) };
    }
    if (apiPath === 'accounts/hosting/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([{ ...mockProject, has_subscription: true }]) };
    }
    if (apiPath === 'accounts/projects/1/phases/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(phases) };
    }
    if (apiPath === 'accounts/projects/1/subscription/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(subscription) };
    }
    if (planRejection && apiPath === 'accounts/projects/1/subscription/' && method === 'PATCH') {
      return { status: 400, contentType: 'application/json', body: JSON.stringify(planRejection) };
    }
    if (apiPath === 'accounts/subscriptions/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([{ ...subscription, pending_payments: 0 }]) };
    }
    if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
    }
    return null;
  });
}

async function navigateFromGlobalHostingToProject(page) {
  await page.goto('/en-us/platform/projects', { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'Hosting', exact: true }).click();
  await expect(page).toHaveURL(/\/en-us\/platform\/payments$/);
  const projectLink = page.getByTestId('billing-hosting-list').getByRole('link', { name: 'E-commerce Platform', exact: true });
  await expect(projectLink).toHaveCount(1);
  await projectLink.click();
  await expect(page).toHaveURL(/\/en-us\/platform\/projects\/1\/payments$/);
}

test.describe('Platform Hosting Subscription — Client selects plan', () => {
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformClient });
  });

  test('client sees hosting plan selection when no subscription exists', {
    // Bug this catches: a broken project row or Hosting link can make plan
    // selection unreachable even when the payments route itself still renders.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocksNoSubscription(page, { user: mockPlatformClient });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    await expect(page.getByRole('heading', { name: 'Activa tu plan de hosting' })).toHaveText('Activa tu plan de hosting');
    await expect(page.getByRole('button', { name: 'Trimestral', exact: true })).toHaveText('Trimestral');
    await expect(page.getByRole('button', { name: 'Semestral', exact: true })).toHaveText('Semestral');
    await expect(page.getByRole('button', { name: 'Cada 9 meses', exact: true })).toHaveText('Cada 9 meses');
  });

  // El plan elegido era amarillo de día, y el botón que lo activa, verde. De noche es como el filtro elegido de las demás páginas.
  for (const [theme, chosen] of [['light', 'rgb(0, 41, 33)'], ['dark', 'rgb(110, 231, 183)']]) {
    const openHosting = async (page) => {
      await page.addInitScript((value) => localStorage.setItem('platform_theme', value), theme);
      await page.goto('/es-co/platform/projects/1/payments', { waitUntil: 'domcontentloaded' });
      return (name) => page.getByRole('button', { name, exact: true });
    };

    test(`the plan that the client chooses is told apart from the others in ${theme}`, {
      tag: [...PLATFORM_HOSTING_SUBSCRIPTION, '@outcome:success', '@role:platform-client'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the way in from the menu is another test; here the plans are measured)
      await setupMocksNoSubscription(page, { user: mockPlatformClient });
      const plan = await openHosting(page);
      await plan('Semestral').click();

      const activate = page.getByRole('button', { name: /^Activar plan/ });
      await expect(activate).toHaveText('Activar plan semestral');
      await expect(activate).toHaveCSS('background-color', chosen);
      await expect(plan('Semestral')).toHaveCSS('background-color', chosen);
      await expect(plan('Trimestral')).not.toHaveCSS('background-color', chosen);
      await expect.poll(() => textContrast(plan('Semestral'))).toBeGreaterThanOrEqual(4.5);
      await expect.poll(() => textContrast(plan('Semestral'), { fill: true })).toBeGreaterThanOrEqual(3);
    });

    test(`the plan that waits for its first payment is told apart from the others in ${theme}`, {
      tag: [...PLATFORM_HOSTING_SUBSCRIPTION, '@outcome:display', '@role:platform-client'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the way in from the menu is another test; here the plans are measured)
      // quality: allow-no-interaction (the plan was chosen before, and what is measured is how it is drawn)
      await setupMocksWithSubscription(page, { user: mockPlatformClient, subscription: { ...mockSubscription, status: 'pending', status_display: 'Pendiente' } });
      const plan = await openHosting(page);

      await expect(page.getByRole('heading', { name: /^Desglose por fase/ })).toHaveText('Desglose por fase · Trimestral');
      await expect(plan('Trimestral')).toHaveCSS('background-color', chosen);
      await expect(plan('Semestral')).not.toHaveCSS('background-color', chosen);
      await expect.poll(() => textContrast(plan('Trimestral'))).toBeGreaterThanOrEqual(4.5);
    });
  }

  test('client can select a plan and activate subscription', {
    tag: [...PLATFORM_HOSTING_SUBSCRIPTION, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocksNoSubscription(page, { user: mockPlatformClient });
    await navigateFromGlobalHostingToProject(page);
    await page.getByRole('heading', { name: 'Activa tu plan de hosting' }).waitFor({ state: 'visible', timeout: 30000 });

    await page.getByRole('button', { name: 'Trimestral' }).click();
    const activateBtn = page.getByRole('button', { name: /activar plan/i });
    await expect(activateBtn).toBeEnabled();
    await activateBtn.click();
  });

  test('selecting the nine-month plan recomputes the total and activates with plan:nine_month', {
    tag: [...PLATFORM_HOSTING_SUBSCRIPTION, '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocksNoSubscription(page, { user: mockPlatformClient });
    await navigateFromGlobalHostingToProject(page);
    await page.getByRole('heading', { name: 'Activa tu plan de hosting' }).waitFor({ state: 'visible', timeout: 30000 });

    await page.getByRole('button', { name: 'Cada 9 meses', exact: true }).click();

    // Total recomputes to the nine-month billing amount (1.350.000 COP).
    await expect(page.getByRole('row').filter({ hasText: 'Total a pagar ahora' })).toContainText('1.350.000');
    const activateBtn = page.getByRole('button', { name: /activar plan cada 9 meses/i });
    await expect(activateBtn).toBeEnabled();

    const [req] = await Promise.all([
      page.waitForRequest((r) => r.url().includes('accounts/projects/1/subscription/') && r.method() === 'POST'),
      activateBtn.click(),
    ]);
    expect(req.postDataJSON()).toMatchObject({ plan: 'nine_month' });
  });

  test('activating a plan fails and re-enables the CTA with the fallback error', {
    // Bug this catches: an activation failure that leaves the CTA
    // permanently disabled, or fails to surface any error, leaving the
    // client stuck with no visible plan and no way to retry.
    tag: [...PLATFORM_HOSTING_SUBSCRIPTION, '@role:platform-client', '@outcome:error'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(mockPlatformClient);
      if (apiPath === 'accounts/projects/1/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockProject) };
      }
      if (apiPath === 'accounts/projects/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject]) };
      }
      if (apiPath === 'accounts/hosting/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([mockProject]) };
      }
      if (apiPath === 'accounts/projects/1/phases/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockPhases) };
      }
      if (apiPath === 'accounts/projects/1/subscription/' && method === 'GET') {
        return { status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'No hay suscripción.' }) };
      }
      if (apiPath === 'accounts/projects/1/subscription/' && method === 'POST') {
        // No `detail` body — exercises the fallback message branch.
        return { status: 500, contentType: 'application/json', body: '{}' };
      }
      if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
      }
      return null;
    });

    await navigateFromGlobalHostingToProject(page);
    await page.getByRole('heading', { name: 'Activa tu plan de hosting' }).waitFor({ state: 'visible', timeout: 30000 });

    await page.getByRole('button', { name: 'Trimestral' }).click();
    const activateBtn = page.getByRole('button', { name: /activar plan/i });
    await expect(activateBtn).toBeEnabled();
    await activateBtn.click();

    await expect(page.getByText('Error activando el plan de hosting.')).toBeVisible({ timeout: 10000 });
    // The CTA re-enables — the client is not stuck with a permanently
    // disabled button and no way to retry.
    await expect(activateBtn).toBeEnabled();
  });

  test('a pending subscription keeps the frequency editable and re-persists on change', {
    // Bug this catches: the frequencyEditable gate regressing so a PENDING
    // subscription's frequency becomes locked (the client could never fix a
    // wrong initial pick before the first payment settles).
    tag: ['@outcome:success', ...PLATFORM_HOSTING_SUBSCRIPTION, '@role:platform-client'],
  }, async ({ page }) => {
    const mockPendingSubscription = {
      ...mockSubscription,
      status: 'pending',
      status_display: 'Pendiente',
      has_payment_source: false,
    };
    let patchBody = null;

    await mockApi(page, async ({ apiPath, method, route }) => {
      if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(mockPlatformClient);
      if (apiPath === 'accounts/projects/1/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...mockProject, has_subscription: true }) };
      }
      if (apiPath === 'accounts/projects/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([{ ...mockProject, has_subscription: true }]) };
      }
      if (apiPath === 'accounts/hosting/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([{ ...mockProject, has_subscription: true }]) };
      }
      if (apiPath === 'accounts/projects/1/phases/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockPhases) };
      }
      if (apiPath === 'accounts/projects/1/subscription/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(mockPendingSubscription) };
      }
      // The frequency pill click persists via PATCH while the subscription
      // is pending — must be mocked or the click hits an unhandled route.
      if (apiPath === 'accounts/projects/1/subscription/' && method === 'PATCH') {
        patchBody = route.request().postDataJSON();
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ ...mockPendingSubscription, ...patchBody }) };
      }
      if (apiPath === 'accounts/subscriptions/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([{ ...mockPendingSubscription, pending_payments: 1 }]) };
      }
      if (apiPath === 'accounts/notifications/unread-count/' && method === 'GET') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: 0 }) };
      }
      return null;
    });

    // quality: allow-deep-link (arrives via projects list -> project row click -> Hosting tab click, mirroring platform-client-documents.spec.js's accepted entry pattern; not a deep link straight to /payments)
    await navigateFromGlobalHostingToProject(page);
    await page.getByRole('heading', { name: /hosting trimestral/i }).waitFor({ state: 'visible', timeout: 30000 });

    // Unlike the active-subscription display test below, the frequency
    // pills ARE visible while pending.
    const nineMonthPill = page.getByRole('button', { name: 'Cada 9 meses', exact: true });
    await expect(nineMonthPill).toBeVisible();

    await Promise.all([
      page.waitForRequest((r) => r.url().includes('accounts/projects/1/subscription/') && r.method() === 'PATCH'),
      nineMonthPill.click(),
    ]);

    expect(patchBody).toMatchObject({ plan: 'nine_month' });
    // The breakdown total recomputes to the nine-month billing amount from the
    // mocked phase tiers (content-bearing, not just a visibility check).
    await expect(page.getByRole('row').filter({ hasText: 'Total cada 9 meses' })).toContainText('1.350.000');
  });

  test('active subscription shows auto-renewal up-to-date card', {
    // Bug this catches: navigation can reach a stale page that omits the
    // active subscription and automatic-renewal state for the client.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocksWithSubscription(page, { user: mockPlatformClient });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    await expect(page.getByRole('heading', { name: 'Hosting Trimestral' })).toHaveText('Hosting Trimestral');
    await expect(page.getByText('Activa', { exact: true })).toHaveText('Activa');
    await expect(page.getByText(/se renueva y cobra automáticamente/i)).toContainText('Se renueva y cobra automáticamente');
  });

  test('client with a started phase in dollars reads who to write to instead of a plan in pesos', {
    // Bug this catches: the amount of a proposal in USD shown as pesos, or an
    // activation button that the server always refuses.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocksNoSubscription(page, { user: mockPlatformClient, phases: [...mockPhases, mockPhaseInDollars] });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    const notice = page.getByTestId('hosting-by-agreement');
    await expect(notice).toContainText('La propuesta de la fase 2 está en USD');
    await expect(notice.getByRole('link', { name: 'team@projectapp.co' })).toHaveAttribute('href', 'mailto:team@projectapp.co');
    await expect(page.getByRole('button', { name: /activar plan/i })).toHaveCount(0);
    await expect(page.locator('#platform-project-payments')).not.toContainText('COP');
  });

  test('client whose only phase is in dollars reads who to write to before it starts', {
    // Bug this catches: "Total a pagar ahora $0 COP" next to a disabled button,
    // for a plan that will never be charged online.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-client'],
  }, async ({ page }) => {
    const upcoming = { ...mockPhaseInDollars, order: 1, hosting_start_date: futureDate(20) };
    await setupMocksNoSubscription(page, { user: mockPlatformClient, phases: [upcoming] });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link like a client)
    await navigateFromGlobalHostingToProject(page);

    await expect(page.getByTestId('hosting-by-agreement')).toContainText('La propuesta de la fase 1 está en USD');
    await expect(page.getByRole('button', { name: /activar plan/i })).toHaveCount(0);
    await expect(page.locator('#platform-project-payments')).not.toContainText('COP');
  });

  test('an active plan lists the phase in dollars apart from its total', {
    // Bug this catches: a phase in USD that never joins the plan still read as
    // one more price in pesos, or as about to be added to it.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-client'],
  }, async ({ page }) => {
    await setupMocksWithSubscription(page, { user: mockPlatformClient, phases: [...mockPhases, mockPhaseInDollars] });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    const row = page.getByRole('row').filter({ hasText: 'Fase 2 · Portal de clientes' });
    await expect(row).toContainText('su propuesta está en USD: el hosting se acuerda aparte');
    await expect(row).not.toContainText('$');
    await expect(page.getByRole('row').filter({ hasText: 'Total trimestral' })).toContainText('$675.000 COP');
  });

  test('a refused frequency change keeps the plan in force and says why', {
    // Bug this catches: the breakdown moving to a frequency the server refused,
    // so the client reads a plan and a total that are not the real ones.
    tag: [...PLATFORM_HOSTING_SUBSCRIPTION, '@role:platform-client', '@outcome:error'],
  }, async ({ page }) => {
    await setupMocksWithSubscription(page, {
      user: mockPlatformClient,
      subscription: { ...mockSubscription, status: 'pending', status_display: 'Pendiente', has_payment_source: false },
      planRejection: { detail: 'La propuesta de la fase 1 está en USD.', code: 'hosting_currency_not_online' },
    });
    await navigateFromGlobalHostingToProject(page);
    await page.getByRole('heading', { name: 'Desglose por fase · Trimestral' }).waitFor({ state: 'visible', timeout: 30000 });

    await page.getByRole('button', { name: 'Cada 9 meses', exact: true }).click();

    await expect(page.getByRole('alert').filter({ hasText: 'La propuesta de la fase 1 está en USD.' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Desglose por fase · Trimestral' })).toBeVisible();
    await expect(page.getByRole('row').filter({ hasText: 'Total trimestral' })).toContainText('$675.000 COP');
  });
});

test.describe('Platform Hosting Subscription — Admin view', () => {
  test.setTimeout(60_000);

  test('admin sees waiting message when no subscription exists', {
    // Bug this catches: admin navigation may reach Hosting without the
    // per-phase tier table or the no-subscription status for that client.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-admin'],
  }, async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocksNoSubscription(page, { user: mockPlatformAdmin });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    await expect(page.getByRole('cell', { name: 'Trimestral', exact: true })).toHaveText('Trimestral');
    await expect(page.getByText('El cliente aún no ha activado su plan de hosting.')).toHaveText('El cliente aún no ha activado su plan de hosting.');
    await expect(page.getByRole('button', { name: /activar plan/i })).not.toBeVisible();
  });

  test('admin reads that the hosting of a phase in dollars is agreed with the client', {
    // Bug this catches: the team reading the amount of a proposal in USD with
    // «COP» next to it, as the price the client would pay online.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-admin'],
  }, async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocksNoSubscription(page, { user: mockPlatformAdmin, phases: [mockPhaseInDollars] });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    await expect(page.getByTestId('phase-hosting-by-agreement-12')).toContainText('Su propuesta está en USD');
    await expect(page.getByRole('columnheader', { name: 'Cobro por ciclo' })).toHaveCount(0);
  });

  test('admin sees subscription status when active', {
    // Bug this catches: an admin can navigate to Hosting but lose the active
    // subscription summary, masking a client's billing state.
    tag: ['@flow:platform-hosting-subscription', '@outcome:display', '@module:platform', '@priority:P1', '@role:platform-admin'],
  }, async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformAdmin });
    await setupMocksWithSubscription(page, { user: mockPlatformAdmin });
    // quality: allow-deep-link (the authenticated platform root lands on the project list; this journey then clicks the project row and Hosting link through the UI)
    await navigateFromGlobalHostingToProject(page);

    await expect(page.getByRole('heading', { name: 'Hosting Trimestral' })).toHaveText('Hosting Trimestral');
    await expect(page.getByText('Activa', { exact: true })).toHaveText('Activa');
  });
});
