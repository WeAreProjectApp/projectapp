/**
 * E2E tests for navbar navigation.
 */
import { test, expect } from '../helpers/test.js';
import { LAYOUT_NAVBAR_NAVIGATION } from '../helpers/flow-tags.js';
import { waitForNuxtApp } from '../helpers/navigation.js';

test.describe('Navbar Navigation', () => {
  test('clicking Blog in the navbar opens the blog listing', {
    tag: [...LAYOUT_NAVBAR_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    // Fails if the navbar Blog link stops routing to the blog listing.
    await page.goto('/');
    const nav = page.getByRole('navigation', { name: 'Main navigation' });
    await expect(nav).toBeVisible({ timeout: 15000 });

    await nav.getByRole('link', { name: /Blog/i }).click();

    await expect(page).toHaveURL(/\/blog/);
  });

  test('signing in from the site opens a page of its own', {
    tag: [...LAYOUT_NAVBAR_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    // Fails if the private area opens inside the public document, together with the tags it loaded.
    await page.goto('/es-co');
    await waitForNuxtApp(page);
    await page.evaluate(() => { window.publicDocument = true; });
    const nav = page.getByRole('navigation', { name: 'Main navigation' });

    await nav.getByRole('link', { name: /Iniciar sesión/i }).click();

    await expect(page).toHaveURL(/\/es-co\/platform\/login/);
    await waitForNuxtApp(page);
    const opened = await page.evaluate(() => ({
      publicDocument: Boolean(window.publicDocument),
      tags: [...document.scripts].filter((script) => script.src.includes('googletagmanager')).length,
    }));
    expect(opened).toEqual({ publicDocument: false, tags: 0 });
  });

  test('the main navigation landmark is present on subpages', {
    tag: [...LAYOUT_NAVBAR_NAVIGATION, '@role:guest'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (landmark-presence smoke; navbar navigation is exercised by the Blog-link test above)
    await page.goto('/en-us/blog');
    const nav = page.getByRole('navigation', { name: 'Main navigation' });
    await expect(nav).toBeVisible({ timeout: 15000 });
    await expect(nav.getByRole('link', { name: /Blog/i })).toBeVisible();
  });
});
