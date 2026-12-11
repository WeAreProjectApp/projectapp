/** Catches missing theme controls, non-persistent cover removal and unreadable theme surfaces (PA-227). */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setPlatformAuth, mockPlatformAdmin, mockPlatformClient } from '../helpers/platform-auth.js';
import { PLATFORM_PROJECT_DETAIL, PLATFORM_SIDEBAR_NAVIGATION } from '../helpers/flow-tags.js';
import { PANEL_VIEWPORTS } from '../../config/responsive.js';
import { textContrast } from '../helpers/text-contrast.js';

const project = {
  id: 1, name: 'Proyecto de contraste', status: 'active', status_label: 'Sin clasificar', progress: 0,
  bugs_open_count: 0, changes_pending_count: 0, client_id: 9002,
  client_name: 'Client E2E', client_email: 'client@e2e-test.com',
};

async function openSummary(page, user, theme) {
  await setPlatformAuth(page, { user });
  await page.addInitScript((value) => localStorage.setItem('platform_theme', localStorage.getItem('platform_theme') || value), theme);
  let profile = { ...user };
  await mockApi(page, async ({ apiPath, method, route }) => {
    if (apiPath === 'platform/features/') return null;
    if (apiPath === 'accounts/me/' && method === 'PATCH') {
      const multipart = route.request().headers()['content-type']?.includes('multipart/form-data');
      profile = { ...profile, ...(multipart ? { custom_cover_image: '/qa-cover.svg', cover_image: '' } : route.request().postDataJSON()) };
    }
    const body = apiPath === 'accounts/me/' ? profile
      : apiPath === 'accounts/projects/1/' ? project
        : apiPath === 'accounts/projects/' ? [project] : [];
    return { status: 200, contentType: 'application/json', body: JSON.stringify(body) };
  });
  await page.goto('/platform', { waitUntil: 'domcontentloaded' });
  await page.getByTestId(/^project-(?:row|card)-1$/).click();
  await expect(page.getByRole('heading', { name: project.name, exact: true })).toHaveText(project.name);
  await expect(page.getByText('Progreso', { exact: true })).toBeVisible();
}

async function attachEvidence(page, testInfo) {
  await testInfo.attach('rendered-theme', {
    body: await page.screenshot({ fullPage: true, animations: 'disabled' }),
    contentType: 'image/png',
  });
}

async function openNavigation(page, viewport) {
  if (viewport.width < 768) {
    await page.getByRole('button', { name: 'Abrir navegación', exact: true }).click();
  }
}

async function openCustomization(page, viewport) {
  await openNavigation(page, viewport);
  await page.getByRole('button', { name: 'Personalizar apariencia', exact: true }).filter({ visible: true }).first().click();
}

async function expectAccountOptionGeometry(option, name) {
  const label = option.getByText(name, { exact: true });
  await label.scrollIntoViewIfNeeded();
  await expect(label).toBeVisible();
  await expect(label).toBeInViewport({ ratio: 1 });
  await expect(option.locator('svg')).toHaveCount(1);

  await expect.poll(() => label.evaluate(element => {
    const text = element.getBoundingClientRect();
    const icon = element.parentElement.querySelector('svg').getBoundingClientRect();
    return {
      iconWidth: Math.round(icon.width),
      iconHeight: Math.round(icon.height),
      gap: Math.round(text.left - icon.right),
      centered: Math.abs((text.top + text.height / 2) - (icon.top + icon.height / 2)) <= 1,
      unclipped: element.scrollWidth <= element.clientWidth,
    };
  }), { message: name }).toEqual({
    iconWidth: 20, iconHeight: 20, gap: 12, centered: true, unclipped: true,
  });
}

async function expectBrandInitials(surface, text) {
  const initials = surface.getByText(text, { exact: true });
  await expect(initials).toBeVisible();
  await expect(initials).toBeInViewport({ ratio: 1 });
  await expect(surface.getByRole('img', { name: 'Avatar', exact: true })).toHaveCount(0);
  await expect(initials).toHaveCSS('color', 'rgb(255, 255, 255)');
  await expect(initials).toHaveCSS('background-color', 'rgb(0, 41, 33)');
  expect(await textContrast(initials)).toBeGreaterThanOrEqual(4.5);
}

async function expectPendingDataModel(page) {
  const projectNav = page.getByRole('complementary').filter({
    has: page.getByRole('link', { name: 'Resumen', exact: true }),
  });
  const item = projectNav.getByText(/^Modelo de datos\s+Pronto$/i);
  const badge = item.getByText(/^Pronto$/i);
  await item.scrollIntoViewIfNeeded();
  await expect(item).toBeVisible();
  await expect(item).toBeInViewport({ ratio: 1 });
  await expect(badge).toBeVisible();
  await expect(badge).toHaveText('PRONTO', { useInnerText: true });
  const hierarchy = await badge.evaluate(element => {
    const badgeStyle = getComputedStyle(element);
    const labelStyle = getComputedStyle(element.parentElement);
    const transparent = 'rgba(0, 0, 0, 0)';

    // The pending row is transparent, so find the surface painted behind it.
    let surface = element.parentElement;
    while (surface.parentElement && getComputedStyle(surface).backgroundColor === transparent) {
      surface = surface.parentElement;
    }
    return {
      badgeSize: Number.parseFloat(badgeStyle.fontSize),
      labelSize: Number.parseFloat(labelStyle.fontSize),
      badgeFill: badgeStyle.backgroundColor,
      outsideFill: getComputedStyle(surface).backgroundColor,
      padded: [
        badgeStyle.paddingInlineStart, badgeStyle.paddingInlineEnd,
        badgeStyle.paddingBlockStart, badgeStyle.paddingBlockEnd,
      ].every(value => Number.parseFloat(value) > 0),
    };
  });
  expect(hierarchy.badgeSize, 'PRONTO is smaller than the module label').toBeLessThan(hierarchy.labelSize);
  expect(hierarchy.badgeFill, 'PRONTO has a painted surface').not.toBe('rgba(0, 0, 0, 0)');
  expect(hierarchy.badgeFill, 'PRONTO fill differs from the surrounding surface').not.toBe(hierarchy.outsideFill);
  expect(hierarchy.padded, 'PRONTO has a surface around its text').toBe(true);
  await expect(item).toHaveAttribute('aria-disabled', 'true');
  await expect(projectNav.getByRole('link', { name: /Modelo de datos/ })).toHaveCount(0);
  expect(await item.getAttribute('href')).toBeNull();
  expect(await textContrast(item), 'Modelo de datos').toBeGreaterThanOrEqual(4.5);
  expect(await textContrast(badge), 'PRONTO').toBeGreaterThanOrEqual(4.5);
}

test.describe('PA-368 platform navigation and account', () => {
  const profiles = [
    { name: 'desktop', viewport: PANEL_VIEWPORTS.desktop, drawer: false },
    { name: 'mobile', viewport: { width: 390, height: 844 }, drawer: true },
  ];
  const actors = [
    { role: 'client', user: mockPlatformClient, initials: 'CE' },
    { role: 'admin', user: mockPlatformAdmin, initials: 'AE' },
  ];

  for (const { name, viewport, drawer } of profiles) {
    test.describe(name, () => {
      test.use({ viewport });
      test.setTimeout(60_000);

      for (const { role, user, initials } of actors) {
        for (const theme of ['light', 'dark']) {
          test(`keeps the account and pending project module readable for ${role} in ${theme}`, {
            tag: [...PLATFORM_SIDEBAR_NAVIGATION, `@role:platform-${role}`, '@outcome:display'],
          }, async ({ page }) => {
            await openSummary(page, { ...user, avatar_display_url: null, is_staff: false }, theme);
            await expect.poll(() => page.locator('html').evaluate(element => element.classList.contains('dark')))
              .toBe(theme === 'dark');

            await test.step('Account labels, icons and initials', async () => {
              if (drawer) {
                const header = page.locator('[data-hosting-offset="top"]').filter({
                  has: page.getByRole('button', { name: 'Abrir navegación', exact: true }),
                });
                await expectBrandInitials(header, initials);
                await openNavigation(page, viewport);
              }

              const sidebar = page.getByRole('complementary').filter({
                has: page.getByRole('link', { name: 'Configuración', exact: true }),
              });
              const navigation = sidebar.getByRole('navigation');
              await expect(navigation.getByRole('link', { name: 'Clientes', exact: true }))
                .toHaveCount(role === 'admin' ? 1 : 0);
              await expectAccountOptionGeometry(navigation.getByRole('link', { name: 'Configuración', exact: true }), 'Configuración');
              const customization = navigation.getByRole('button', {
                name: drawer ? 'Personaliza' : 'Personalizar apariencia', exact: true,
              });
              await expectAccountOptionGeometry(customization, 'Personaliza');
              await expectBrandInitials(sidebar, initials);

              if (drawer) {
                await sidebar.getByRole('button', { name: 'Cerrar navegación', exact: true }).click();
                await expect(sidebar).toBeHidden();
              }
            });

            await test.step('Projects show a readable, disabled data model item', () => expectPendingDataModel(page));
          });
        }
      }
    });
  }
});

for (const [profile, viewport] of Object.entries(PANEL_VIEWPORTS)) {
  test.describe(`Platform theme ${profile}`, () => {
    test.use({ viewport });
    test.setTimeout(60_000);

    for (const [theme, target, action, nextAction] of [
      ['dark', 'light', 'Switch to light mode', 'Switch to dark mode'],
      ['light', 'dark', 'Switch to dark mode', 'Switch to light mode'],
    ]) {
      for (const [role, user] of [['admin', mockPlatformAdmin], ['client', mockPlatformClient]]) {
        test(`persists the visible theme selection for ${role} from ${theme}`, {
          tag: ['@outcome:success', ...PLATFORM_SIDEBAR_NAVIGATION, `@role:platform-${role}`],
        }, async ({ page }, testInfo) => {
          await openSummary(page, user, theme);
          const surface = () => page.getByText('Progreso', { exact: true }).evaluate((element) => getComputedStyle(element.parentElement).backgroundColor);
          const originalSurface = await surface();
          await openNavigation(page, viewport);

          await page.getByRole('button', { name: action, exact: true }).filter({ visible: true }).click();

          await expect(page.getByRole('button', { name: nextAction, exact: true }).filter({ visible: true })).toHaveAccessibleName(nextAction);
          await expect.poll(surface).not.toBe(originalSurface);
          const selectedSurface = await surface();
          expect(await page.evaluate(() => localStorage.getItem('platform_theme'))).toBe(target);

          await page.reload({ waitUntil: 'domcontentloaded' });
          await expect(page.getByRole('heading', { name: project.name, exact: true })).toHaveText(project.name);
          await openNavigation(page, viewport);

          await expect(page.getByRole('button', { name: nextAction, exact: true }).filter({ visible: true })).toHaveAccessibleName(nextAction);
          await expect.poll(surface).toBe(selectedSurface);
          await attachEvidence(page, testInfo);
        });

        test(`keeps summary text readable for ${role} in ${theme}`, {
          tag: ['@outcome:display', ...PLATFORM_PROJECT_DETAIL, `@role:platform-${role}`],
        }, async ({ page }, testInfo) => {
          await openSummary(page, user, theme);
          // An empty phase list used a fixed green at 60% opacity (2.63:1 in dark).
          await expect(page.getByText('Este proyecto no tiene fases vinculadas todavía.', { exact: true })).toBeVisible();

          for (const label of ['Progreso', 'Bugs abiertos', 'Solicitudes pendientes', 'Próximo pago de hosting', 'Este proyecto no tiene fases vinculadas todavía.']) {
            expect(await textContrast(page.getByText(label, { exact: true })), label).toBeGreaterThanOrEqual(4.5);
          }
          await attachEvidence(page, testInfo);
        });
      }

      test(`applies ${theme} surfaces to phase selection`, {
        tag: ['@outcome:display', ...PLATFORM_PROJECT_DETAIL, '@role:platform-admin'],
      }, async ({ page }, testInfo) => {
        await openSummary(page, mockPlatformAdmin, theme);
        const surface = await page.getByText('Progreso', { exact: true }).evaluate((element) => getComputedStyle(element.parentElement).backgroundColor);

        await page.getByRole('button', { name: /Agregar fase desde propuesta del cliente/ }).click();

        const dialog = page.getByRole('dialog', { name: 'Agregar fases', exact: true });
        await expect(dialog).toBeVisible();
        expect(await dialog.getByRole('heading').evaluate((element) => getComputedStyle(element.parentElement.parentElement).backgroundColor)).toBe(surface);
        expect(await textContrast(dialog.getByRole('heading'))).toBeGreaterThanOrEqual(4.5);
        await attachEvidence(page, testInfo);
      });

      test(`applies ${theme} surfaces to interface customization`, {
        tag: ['@outcome:display', ...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
      }, async ({ page }, testInfo) => {
        await openSummary(page, mockPlatformAdmin, theme);
        const surface = await page.getByText('Progreso', { exact: true }).evaluate((element) => getComputedStyle(element.parentElement).backgroundColor);

        await openCustomization(page, viewport);

        const dialog = page.getByRole('dialog', { name: 'Personalizar interfaz', exact: true });
        await expect(dialog).toBeVisible();
        expect(await dialog.getByRole('heading').evaluate((element) => getComputedStyle(element.parentElement.parentElement.parentElement).backgroundColor)).toBe(surface);
        expect(await textContrast(dialog.getByText('Escoge un color y una imagen para hacer tuyo este espacio.', { exact: true }))).toBeGreaterThanOrEqual(4.5);
        await attachEvidence(page, testInfo);
      });

      test(`persists custom cover removal in ${theme}`, {
        tag: ['@outcome:success', ...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
      }, async ({ page }, testInfo) => {
        await page.route('**/qa-cover.svg', (route) => route.fulfill({
          contentType: 'image/svg+xml',
          body: '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#050c0a"/></svg>',
        }));
        await openSummary(page, { ...mockPlatformAdmin, custom_cover_image: '/qa-cover.svg' }, theme);
        await expect(page.getByTestId('platform-cover')).toBeVisible();
        await openCustomization(page, viewport);
        const customization = page.getByRole('dialog', { name: 'Personalizar interfaz', exact: true });

        await customization.getByRole('button', { name: 'Quitar', exact: true }).click();

        await expect(page.getByTestId('platform-cover')).toHaveCount(0);
        await customization.getByRole('button', { name: 'Cerrar personalización', exact: true }).click();
        await page.reload({ waitUntil: 'domcontentloaded' });
        await expect(page.getByRole('heading', { name: project.name, exact: true })).toHaveText(project.name);
        await expect(page.getByTestId('platform-cover')).toHaveCount(0);
        await openCustomization(page, viewport);
        await expect(customization.getByRole('button', { name: 'Quitar', exact: true })).toHaveCount(0);
        await attachEvidence(page, testInfo);
      });

      for (const [family, shade] of [['Esmerald', 0], ['Esmerald', 8], ['Yellow', 4]]) {
        test(`keeps personalized actions readable with ${family} ${shade} in ${theme}`, {
          tag: ['@outcome:display', ...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
        }, async ({ page }, testInfo) => {
          await openSummary(page, mockPlatformAdmin, theme);
          await openCustomization(page, viewport);
          const customization = page.getByRole('dialog', { name: 'Personalizar interfaz', exact: true });
          await customization.getByTitle(family, { exact: true }).nth(shade).click();
          await customization.getByRole('button', { name: 'Cerrar personalización', exact: true }).click();
          await expect(customization).toBeHidden();

          await page.getByRole('button', { name: 'Editar', exact: true }).click();

          const save = page.getByRole('dialog', { name: 'Editar proyecto', exact: true }).getByRole('button', { name: 'Guardar cambios', exact: true });
          expect(await textContrast(save)).toBeGreaterThanOrEqual(4.5);
          await save.hover();
          expect(await textContrast(save)).toBeGreaterThanOrEqual(4.5);
          await attachEvidence(page, testInfo);
        });
      }

      for (const [cover, color] of [['bright', '#fafafa'], ['dark', '#050c0a']]) {
        test(`keeps status readable over a ${cover} cover in ${theme}`, {
          tag: ['@outcome:display', ...PLATFORM_SIDEBAR_NAVIGATION, '@role:platform-admin'],
        }, async ({ page }, testInfo) => {
          await page.route('**/qa-cover.svg', (route) => route.fulfill({
            contentType: 'image/svg+xml',
            body: `<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="${color}"/></svg>`,
          }));
          await openSummary(page, mockPlatformAdmin, theme);
          await openCustomization(page, viewport);
          const customization = page.getByRole('dialog', { name: 'Personalizar interfaz', exact: true });
          await customization.locator('input[type="file"]').setInputFiles({
            name: 'cover.svg', mimeType: 'image/svg+xml',
            buffer: Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="${color}"/></svg>`),
          });
          await expect(page.getByTestId('platform-cover')).toBeVisible();
          await customization.getByRole('button', { name: 'Cerrar personalización', exact: true }).click();
          await expect(customization).toBeHidden();

          expect(await textContrast(page.getByText('Sin clasificar', { exact: true }))).toBeGreaterThanOrEqual(4.5);
          expect(await textContrast(page.getByText('Progreso', { exact: true }))).toBeGreaterThanOrEqual(4.5);
          await attachEvidence(page, testInfo);
        });
      }
    }
  });
}
