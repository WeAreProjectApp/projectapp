/** The colours of the portal: every state can be read and none takes the one that the account chose; the choice and the main action are of the brand. */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { PLATFORM_ADMIN_CLIENT_DETAIL, PLATFORM_ADMIN_PROJECT_CREATE, PLATFORM_BUG_REPORTS, PLATFORM_NOTIFICATIONS, PLATFORM_PROJECT_LIST } from '../helpers/flow-tags.js';
import { setPlatformAuth, mockPlatformAdmin, mockPlatformClient } from '../helpers/platform-auth.js';
import { textContrast } from '../helpers/text-contrast.js';

const project = { id: 1, name: 'Biblioteca', status: 'active', progress: 0, client_id: 9002 };
const projects = [[2, 'En curso', 'operating', 'emerald', 'Biblioteca'], [3, 'En pausa', 'suspended', 'orange', 'Museo']].map(([id, state, effect, color, name]) => ({
  ...project, id, name, status_label: state, current_state: { id, name: state, operational_effect: effect, color },
}));
const bugs = [['reported', 'critical'], ['confirmed', 'high'], ['fixing', 'medium'], ['qa', 'low'], ['resolved', 'low']].map(([status, severity], index) => ({
  id: index + 1, title: `Reporte ${index + 1}`, description: '', status, severity, steps_to_reproduce: [], environment: 'production',
  is_recurring: true, source_requirement: { title: 'Reservar un libro' }, comments_count: 0, created_at: '2026-01-10T10:00:00Z',
}));
const client = { last_name: 'Díaz', company_name: 'Biblioteca', phone: '', is_active: true, created_at: '2026-01-10T10:00:00Z' };
const clients = [
  { ...client, user_id: 1, first_name: 'Nora', email: 'nora@example.test', is_onboarded: true },
  { ...client, user_id: 2, first_name: 'Iván', email: 'ivan@example.test', is_onboarded: false },
];
const BRAND = 'rgb(0, 41, 33)';
const SUCCESS = { light: 'rgb(6, 95, 70)', dark: 'rgb(110, 231, 183)' };

/** The account chose red, the colour of an error: that is where a success painted with it says the opposite. */
async function open(page, path, { user, theme = 'light', colour = '#c62828', answers = {} }) {
  const account = { ...user, theme_color: colour };
  await setPlatformAuth(page, { user: account });
  await page.addInitScript((value) => localStorage.setItem('platform_theme', value), theme);
  await mockApi(page, ({ apiPath, method }) => {
    const known = { 'accounts/me/': account, 'accounts/notifications/unread-count/': { count: 3 }, ...answers };
    return method === 'GET' && known[apiPath] ? { status: 200, contentType: 'application/json', body: JSON.stringify(known[apiPath]) } : null;
  });
  await page.goto(path, { waitUntil: 'domcontentloaded' });
}

/** Every letter reaches 4.5 over what is behind it, once the entrance of the page has finished. */
const expectReadable = (texts) => expect.poll(async () => {
  const unreadable = {};
  for (const [name, locator] of Object.entries(texts)) {
    const contrast = await textContrast(locator);
    if (contrast < 4.5) unreadable[name] = contrast.toFixed(1);
  }
  return unreadable;
}).toEqual({});

test.describe('Platform state colours', () => {
  test.setTimeout(60_000);

  for (const theme of ['light', 'dark']) {
    test(`the states of a bug can be read in ${theme}`, {
      tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:display'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the list of the project is what is measured)
      // quality: allow-no-interaction (what is measured is how the list is drawn)
      await open(page, '/es-co/platform/projects/1/bugs', { user: mockPlatformClient, theme, answers: { 'accounts/projects/1/': project, 'accounts/projects/1/bug-reports/': bugs } });
      const row = (index) => page.getByRole('row', { name: `Reporte ${index}` });
      const text = (index, name) => row(index).getByText(name, { exact: true });

      await expect(text(5, 'Resuelto por equipo')).toHaveCSS('color', SUCCESS[theme]);
      await expectReadable({
        reportado: text(1, 'Reportado'), confirmado: text(2, 'Confirmado'), 'en corrección': text(3, 'En corrección'), 'en QA': text(4, 'En QA'), resuelto: text(5, 'Resuelto por equipo'),
        crítica: text(1, 'Crítica'), alta: text(2, 'Alta'), media: text(3, 'Media'), recurrente: text(1, 'Recurrente'), requerimiento: text(1, 'Sobre: Reservar un libro'),
      });
    });

    test(`an active client is told apart from one that has not signed in yet in ${theme}`, {
      tag: [...PLATFORM_ADMIN_CLIENT_DETAIL, '@role:platform-admin', '@outcome:display'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the list of clients is the entry point of each one)
      await open(page, '/es-co/platform/clients', { user: mockPlatformAdmin, theme, answers: { 'accounts/clients/': clients, 'accounts/clients/1/': clients[0], 'accounts/clients/2/': clients[1] } });
      await page.getByRole('row', { name: 'Nora Díaz' }).click();
      const active = page.getByText('Activo', { exact: true });
      await expect(active).toHaveCSS('color', SUCCESS[theme]);
      await expectReadable({ activo: active, 'avisos sin leer': page.getByRole('link', { name: /Notificaciones/ }).getByText('3', { exact: true }) });

      await page.goBack();
      await page.getByRole('row', { name: 'Iván Díaz' }).click();
      const waiting = page.getByText('Pendiente', { exact: true });
      await expect(waiting).not.toHaveCSS('color', SUCCESS[theme]);
      await expectReadable({ pendiente: waiting });
    });
  }

  // De noche, con ocho de los colores que se pueden elegir, las marcas tomaban uno que no se leía sobre el fondo de la guía.
  test('the marks of a guide can be read with any colour of the account', {
    tag: [...PLATFORM_BUG_REPORTS, '@role:platform-client', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the guide of the list is what is measured)
    // quality: allow-no-interaction (what is measured is how the guide is drawn)
    await open(page, '/es-co/platform/projects/1/bugs', { user: mockPlatformClient, theme: 'dark', colour: '#8a1c1c', answers: { 'accounts/projects/1/': project, 'accounts/projects/1/bug-reports/': bugs } });
    const line = page.getByRole('listitem').filter({ hasText: 'Qué contar:' });

    await expect(line).toBeVisible();
    await expect.poll(() => textContrast(line, { marker: true })).toBeGreaterThanOrEqual(4.5);
  });

  // De día el botón era amarillo, y de noche, el filtro. En el menú de noche lo elegido va en gris, porque la marca es la de su fondo.
  for (const [theme, menu, choice] of [['light', BRAND, BRAND], ['dark', 'rgba(255, 255, 255, 0.1)', 'rgb(110, 231, 183)']]) {
    test(`the main action is of the same colour as what is chosen in ${theme}`, {
      tag: [...PLATFORM_PROJECT_LIST, '@role:platform-admin', '@outcome:display'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the list of projects is what is measured)
      // quality: allow-no-interaction (what is measured is how the list is drawn)
      await open(page, '/es-co/platform/projects', { user: mockPlatformAdmin, theme, colour: '', answers: { 'accounts/projects/': projects } });
      const chosen = page.getByRole('link', { name: 'Proyectos', exact: true });
      const filter = page.getByRole('button', { name: 'Todos', exact: true });
      const action = page.getByRole('button', { name: 'Nuevo proyecto' });

      await expect(chosen).toHaveCSS('background-color', menu);
      await expect(filter).toHaveCSS('background-color', choice);
      await expect(action).toHaveCSS('background-color', choice);
      await expectReadable({ página: chosen, filtro: filter, acción: action });
    });

    test(`what was not read has a mark that can be seen in ${theme}`, {
      tag: [...PLATFORM_NOTIFICATIONS, '@role:platform-client', '@outcome:display'],
    }, async ({ page }) => {
      // quality: allow-deep-link (the list of notices is what is measured)
      // quality: allow-no-interaction (what is measured is how the list is drawn)
      // The palest colour that an account can choose: painted with it, the mark would get lost by day.
      await open(page, '/es-co/platform/notifications', { user: mockPlatformClient, theme, colour: '#fffde7', answers: { 'accounts/notifications/': [
        { id: 1, type: 'general', title: 'Sin leer', message: '', is_read: false, created_at: '2026-01-10T10:00:00Z' }, { id: 2, type: 'general', title: 'Leída', message: '', is_read: true, created_at: '2026-01-09T10:00:00Z' }] } });
      const mark = page.getByTestId('notification-unread');

      await expect(mark).toHaveCount(1);
      await expect.poll(() => textContrast(mark, { fill: true })).toBeGreaterThanOrEqual(3);
    });
  }

  test('choosing another filter moves the colour to it', {
    tag: [...PLATFORM_PROJECT_LIST, '@role:platform-admin', '@outcome:success'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the list of projects is the entry point of its filters)
    await open(page, '/es-co/platform/projects', { user: mockPlatformAdmin, colour: '', answers: { 'accounts/projects/': projects } });
    const filter = (name) => page.getByRole('button', { name, exact: true });
    await filter('En pausa').click();

    await expect(filter('En pausa')).toHaveCSS('background-color', BRAND);
    await expect(filter('Todos')).not.toHaveCSS('background-color', BRAND);
    await expect(page.getByText('Museo')).toBeVisible();
    await expect(page.getByText('Biblioteca')).toHaveCount(0);
  });

  test('a field shows that it is the one in use', {
    tag: [...PLATFORM_ADMIN_PROJECT_CREATE, '@role:platform-admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-deep-link (the list of projects is the entry point of the form)
    await open(page, '/es-co/platform/projects', { user: mockPlatformAdmin, colour: '', answers: { 'accounts/projects/': [], 'accounts/clients/': clients, 'accounts/proposals/': [] } });
    await page.getByRole('button', { name: 'Nuevo proyecto' }).click();
    const name = page.getByPlaceholder('Ej: Plataforma E-commerce');
    await name.blur();
    await expect(name).toHaveCSS('border-color', 'rgb(229, 231, 235)');

    await name.focus();
    await expect(name).toHaveCSS('border-color', 'rgb(16, 185, 129)');
  });
});
