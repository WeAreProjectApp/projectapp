/**
 * E2E tests for platform sidebar navigation flow.
 *
 * @flow:platform-sidebar-navigation
 * Covers: sidebar render with navigation links, active link highlighting,
 *         admin-only links visibility, client restricted links,
 *         logout action, mobile drawer toggle.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PLATFORM_SIDEBAR_NAVIGATION } from '../helpers/flow-tags.js';
import {
  setPlatformAuth,
  mockPlatformAdmin,
  mockPlatformClient,
} from '../helpers/platform-auth.js';
import { textContrast } from '../helpers/text-contrast.js';

const meResponse = (user) => ({
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify(user),
});

test.describe('Platform initials palette', () => {
  test.setTimeout(60_000);
  for (const mode of ['light', 'dark']) {
    test(`keeps the initials brand pair with a light personal palette in ${mode} mode`, {
      tag: [...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin', '@outcome:display'],
    }, async ({ page }) => {
      // Bug caught: inheriting the personalized primary could replace the agreed avatar pair.
      const user = { ...mockPlatformAdmin, theme_color: '#F0FF3D' };
      await setPlatformAuth(page, { user });
      await setupSidebarMocks(page, user);
      await page.addInitScript(theme => localStorage.setItem('platform_theme', theme), mode);
      await page.goto('/platform', { waitUntil: 'domcontentloaded' });
      const sidebar = page.getByRole('complementary');
      await sidebar.getByRole('link', { name: 'Configuración', exact: true }).click();
      await expect(page).toHaveURL(/\/platform\/profile$/);

      const initials = sidebar.getByText('AE', { exact: true });
      await expect(initials).toHaveCSS('background-color', 'rgb(0, 41, 33)');
      await expect(initials).toHaveCSS('color', 'rgb(255, 255, 255)');
    });
  }
});

function setupSidebarMocks(page, user) {
  return mockApi(page, async ({ apiPath, method }) => {
    if (apiPath === 'accounts/me/' && method === 'GET') return meResponse(user);
    if (apiPath.startsWith('accounts/clients/')) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
    }
    if (apiPath.startsWith('accounts/projects/')) {
      return { status: 200, contentType: 'application/json', body: JSON.stringify([]) };
    }
    return null;
  });
}

test.describe('Platform Sidebar — Admin', () => {
  // SPA routes need longer timeout for Vite on-demand compilation on dev server
  test.setTimeout(60_000);

  test.beforeEach(async ({ page }) => {
    await setPlatformAuth(page, { user: mockPlatformAdmin });
  });

  test('renders sidebar with admin navigation links', {
    tag: ['@outcome:display', ...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (layout chrome; the flow's interactive path is covered at :66-75)
    await setupSidebarMocks(page, mockPlatformAdmin);
    await page.goto('/platform/projects', { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('link', { name: /notificaciones/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /proyectos/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /clientes/i })).toBeVisible();
  });

  test('sidebar shows user display name and initials', {
    tag: ['@outcome:display', ...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupSidebarMocks(page, mockPlatformAdmin);
    await page.goto('/platform/projects', { waitUntil: 'domcontentloaded' });

    // Scope to the desktop sidebar landmark: the mobile top bar renders the
    // same initials markup off-screen (md:hidden), which would otherwise
    // collide in strict mode.
    const sidebar = page.getByRole('complementary');
    // Exact match avoids partial-text hits elsewhere on the page.
    await expect(sidebar.getByText('Admin E2E', { exact: true })).toBeVisible();
    // Initials are derived from first/last name ("Admin E2E" -> "AE"); this
    // catches a regression in the userInitials getter that the name-only
    // assertion above would miss.
    await expect(sidebar.getByText('AE', { exact: true })).toBeVisible();
  });

  test('navigating to projects page via sidebar link works', {
    tag: [...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
  }, async ({ page }) => {
    await setupSidebarMocks(page, mockPlatformAdmin);
    await page.goto('/platform/clients', { waitUntil: 'domcontentloaded' });

    await page.getByRole('link', { name: /proyectos/i }).click();
    await page.waitForURL('**/platform/projects', { timeout: 30000 });
    await expect(page).toHaveURL(/\/platform\/projects/);
  });
});

// El tema iba centrado y «Contraer» se iba al otro extremo: cada fila empezaba en un sitio.
test.describe('Platform Sidebar — Lower block', () => {
  test.setTimeout(60_000);

  /** The account, the theme and the three actions, on what the eye sees: the circle and the drawing of each button. */
  function lowerBlock(page) {
    const bar = page.getByRole('complementary');
    // «Personalizar apariencia» is also in the menu above: the one of this block is the last one.
    const drawing = (name) => bar.getByRole('button', { name }).last().locator('svg');
    return [bar.getByText('AE', { exact: true }), drawing(/^Activar modo/), drawing('Personalizar apariencia'), drawing('Cerrar sesión'), drawing(/^(Colapsar|Expandir) barra lateral$/)];
  }
  const boxes = (page) => Promise.all(lowerBlock(page).map((part) => part.boundingBox()));
  const spread = (values) => Math.max(...values) - Math.min(...values);
  const startsApart = async (page) => spread((await boxes(page)).slice(0, 3).map(({ x }) => x));

  async function openProjects(page, user = mockPlatformAdmin) {
    await setPlatformAuth(page, { user });
    await setupSidebarMocks(page, user);
    await page.goto('/es-co/platform/projects', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('complementary').getByText('AE', { exact: true })).toHaveText('AE');
  }

  test('the account, the theme and the actions start on the same line', {
    tag: [...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the bar is on every page of the portal)
    // quality: allow-no-interaction (what is measured is how the block is drawn)
    await openProjects(page);

    await expect.poll(() => startsApart(page)).toBeLessThanOrEqual(1);
    const [, , customize, leave, collapse] = (await boxes(page)).map(({ x }) => x);
    expect(Math.abs((collapse - leave) - (leave - customize))).toBeLessThanOrEqual(1);
  });

  test('folded, every control stays in one column and comes back to its place', {
    tag: [...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin', '@outcome:success'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the bar is on every page of the portal)
    await openProjects(page);
    const bar = page.getByRole('complementary');
    await bar.getByRole('button', { name: 'Colapsar barra lateral' }).click();
    await expect.poll(async () => spread((await boxes(page)).map(({ x, width }) => x + width / 2))).toBeLessThanOrEqual(1);

    const edges = await bar.boundingBox();
    const parts = await boxes(page);
    expect(parts.filter(({ x, width }) => x < edges.x || x + width > edges.x + edges.width)).toEqual([]);
    expect(parts.slice(1).filter(({ y }, index) => y < parts[index].y + parts[index].height)).toEqual([]);

    await bar.getByRole('button', { name: 'Expandir barra lateral' }).click();
    await expect.poll(() => startsApart(page)).toBeLessThanOrEqual(1);
    await expect(bar.getByText('Admin E2E', { exact: true })).toHaveText('Admin E2E');
  });

  test('the name of the account can be read with its own colour', {
    tag: [...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the bar is on every page of the portal)
    // quality: allow-no-interaction (what is measured is how the block is drawn)
    // The published stylesheet is minified and says #fff. With that value the name was white on white.
    await page.addInitScript(() => document.addEventListener('DOMContentLoaded', () => {
      const published = document.createElement('style');
      published.textContent = 'html:not(.dark) { --color-surface: #fff }';
      document.head.append(published);
    }));
    await openProjects(page, { ...mockPlatformAdmin, theme_color: '#fac6d9' });
    const bar = page.getByRole('complementary');

    await expect.poll(() => textContrast(bar.getByText('Admin E2E', { exact: true }))).toBeGreaterThanOrEqual(4.5);
    await expect.poll(() => textContrast(bar.getByText('ProjectApp', { exact: true }))).toBeGreaterThanOrEqual(4.5);
  });
});

test.describe('Platform Sidebar — Client', () => {
  // SPA routes need longer timeout for Vite on-demand compilation on dev server
  test.setTimeout(60_000);

  test('client sidebar does not show admin-only links like Clientes', {
    tag: [...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-client'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (layout chrome; the flow's interactive path is covered at :66-75)
    await setPlatformAuth(page, { user: mockPlatformClient });
    await setupSidebarMocks(page, mockPlatformClient);
    await page.goto('/platform/projects', { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('link', { name: /proyectos/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /clientes/i })).not.toBeVisible();
  });
});
