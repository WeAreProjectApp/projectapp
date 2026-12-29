/**
 * E2E tests for locale switching via the navbar language toggle.
 */
import { test, expect } from '../helpers/test.js';
import { expectChosenLocale } from '../helpers/chosen-locale.js';
import { LAYOUT_LOCALE_SWITCH } from '../helpers/flow-tags.js';
import { waitForNuxtApp } from '../helpers/navigation.js';

async function expectNoLocaleData(page) {
  // A prerendered page can look ready before the startup plugins have run.
  await waitForNuxtApp(page);
  const keys = ['preferred_locale', 'chosen_locale'];
  const cookies = await page.context().cookies();
  expect(cookies.filter(({ name }) => keys.includes(name))).toEqual([]);
  expect(await page.evaluate((names) => names.map((name) => localStorage.getItem(name)), keys))
    .toEqual([null, null]);
}

test.describe('Locale Switch', () => {
  test.setTimeout(60_000);

  test('the language toggle switches from English to Spanish', {
    tag: [...LAYOUT_LOCALE_SWITCH, '@role:guest'],
  }, async ({ page }) => {
    // Fails if the Spanish choice is lost on the next English page visit.
    await page.goto('/en-us', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/en-us/);
    await waitForNuxtApp(page);

    await page.getByRole('button', { name: /Switch to Spanish/i }).first().click();

    await expect(page).toHaveURL(/\/es-co/);
    await expectChosenLocale(page, 'es-co');

    await page.goto('/en-us', { waitUntil: 'domcontentloaded' });
    await waitForNuxtApp(page);
    await expectChosenLocale(page, 'es-co');
    expect(await page.evaluate(() => localStorage.getItem('chosen_locale'))).toBe('es-co');
  });

  test('the language toggle switches from Spanish to English', {
    tag: [...LAYOUT_LOCALE_SWITCH, '@role:guest'],
  }, async ({ page }) => {
    // Fails if the English toggle changes the URL without saving the choice.
    await page.goto('/es-co', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/es-co/);
    await waitForNuxtApp(page);

    await page.getByRole('button', { name: /Switch to English/i }).first().click();

    await expect(page).toHaveURL(/\/en-us/);
    await expectChosenLocale(page, 'en-us');
    expect(await page.evaluate(() => localStorage.getItem('chosen_locale'))).toBe('en-us');
  });

  test('opening a Spanish page saves no language', {
    tag: [...LAYOUT_LOCALE_SWITCH, '@role:guest'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (a visit alone must never count as a choice)
    await page.goto('/es-co', { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('button', { name: 'Switch to English' }).first()).toBeEnabled();
    await expectNoLocaleData(page);
  });

  test('startup discards the language left by a previous version', {
    tag: [...LAYOUT_LOCALE_SWITCH, '@role:guest'],
  }, async ({ page, baseURL }) => {
    // quality: allow-no-interaction (startup must discard both old values without creating a choice)
    await page.context().addCookies([{ name: 'preferred_locale', value: 'es-co', url: baseURL }]);
    await page.addInitScript(() => localStorage.setItem('preferred_locale', 'es-co'));

    await page.goto('/en-us', { waitUntil: 'domcontentloaded' });

    await expect(page.getByRole('button', { name: 'Switch to Spanish' }).first()).toBeEnabled();
    await expectNoLocaleData(page);
  });
});
