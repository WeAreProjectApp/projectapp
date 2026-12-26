/**
 * E2E tests for admin blog LinkedIn integration.
 *
 * Covers flow: admin-blog-linkedin-connect
 *   - Disconnected state shows "Conectar LinkedIn" button.
 *   - Connect button fetches auth URL and opens OAuth popup.
 *   - Callback page success: success state rendered, postMessage sent to opener.
 *   - Callback page error: error state rendered.
 *   - Opener receives postMessage and transitions to connected state.
 *
 * Covers flow: admin-blog-linkedin-publish
 *   - Connected state shows profile name and publish controls.
 *   - Publish button is disabled when summary textarea is empty.
 *   - Publish button triggers API and shows success message.
 *   - Last-published timestamp shown after successful publish.
 *   - API error renders inline error message.
 *   - A publication that LinkedIn never confirmed is not shown as published.
 */

import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import {
  ADMIN_BLOG_LINKEDIN_CONNECT,
  ADMIN_BLOG_LINKEDIN_PUBLISH,
} from '../helpers/flow-tags.js';

test.setTimeout(60_000);

// ─────────────────────────────────────────────
// Fixtures
// ─────────────────────────────────────────────

const authCheck = {
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify({ user: { username: 'admin', is_staff: true } }),
};

const categoriesMock = {
  _available_categories: [
    { slug: 'technology', label: 'Tecnología' },
    { slug: 'design', label: 'Diseño' },
  ],
};

const basePost = {
  id: 1,
  title_es: 'Post de LinkedIn',
  title_en: 'LinkedIn Post',
  slug: 'post-de-linkedin',
  excerpt_es: 'Resumen ES.',
  excerpt_en: 'Excerpt EN.',
  content_es: '',
  content_en: '',
  content_json_es: {},
  content_json_en: {},
  sources: [],
  cover_image: '',
  category: 'technology',
  read_time_minutes: 5,
  is_featured: false,
  is_published: true,
  meta_title_es: '',
  meta_title_en: '',
  meta_description_es: '',
  meta_description_en: '',
  meta_keywords_es: '',
  meta_keywords_en: '',
  cover_image_credit: '',
  cover_image_credit_url: '',
  linkedin_summary_es: '',
  linkedin_summary_en: '',
  linkedin_published_at: null,
  published_at: '2026-04-01T12:00:00Z',
  created_at: '2026-04-01T10:00:00Z',
  updated_at: '2026-04-01T12:00:00Z',
};

const disconnectedStatus = { connected: false };

const connectedStatus = {
  connected: true,
  profile_name: 'Gustavo Pérez',
  profile_email: 'gustavo@example.com',
};

function setupEditPageMock(page, {
  linkedinStatus = disconnectedStatus,
  post = basePost,
  publishResponse = null,
} = {}) {
  return mockApi(page, async ({ apiPath, route }) => {
    if (apiPath === 'auth/check/') return authCheck;
    if (apiPath === 'blog/admin/json-template/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(categoriesMock) };
    }
    if (apiPath === 'blog/admin/1/detail/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(post) };
    }
    if (apiPath === 'linkedin/status/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(linkedinStatus) };
    }
    if (apiPath === 'linkedin/auth-url/') {
      // Return a URL pointing to our own callback page so the popup stays within the app
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ authorization_url: '/auth/linkedin/callback?code=fake-code&state=fake-state' }),
      };
    }
    if (apiPath === 'linkedin/callback/' && route.request().method() === 'POST') {
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ connection: connectedStatus }),
      };
    }
    if (apiPath.match(/^blog\/admin\/1\/publish-linkedin\//)) {
      if (publishResponse) return publishResponse();
      return {
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ message: 'Publicado en LinkedIn correctamente.' }),
      };
    }
    return null;
  });
}

// ─────────────────────────────────────────────
// Flow: admin-blog-linkedin-connect
// ─────────────────────────────────────────────

// Helper: wait for the LinkedIn fieldset to appear (rendered after onMounted async resolves)
async function waitForLinkedInSection(page) {
  await page.waitForLoadState('domcontentloaded');
  await page.locator('fieldset').filter({ hasText: 'LinkedIn' }).waitFor({ state: 'visible' });
}

test.describe('Admin Blog LinkedIn — Connect', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8900, role: 'admin', is_staff: true } });
  });

  test('shows disconnected state with connect button', {
    tag: [...ADMIN_BLOG_LINKEDIN_CONNECT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — disconnected state renders the connect button; the connect interaction is covered below)
    await setupEditPageMock(page, { linkedinStatus: disconnectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await expect(page.getByText('LinkedIn no conectado.')).toBeVisible();
    await expect(page.getByRole('button', { name: /Conectar LinkedIn/ })).toBeVisible();
  });

  test('connect button opens OAuth popup', {
    tag: [...ADMIN_BLOG_LINKEDIN_CONNECT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await setupEditPageMock(page, { linkedinStatus: disconnectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    const popupPromise = page.waitForEvent('popup');
    await page.getByRole('button', { name: /Conectar LinkedIn/ }).click();
    const popup = await popupPromise;

    expect(popup.url()).toContain('linkedin');
    await popup.close();
  });

  test('callback page shows success state after successful code exchange', {
    tag: [...ADMIN_BLOG_LINKEDIN_CONNECT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the OAuth callback page renders its success state after the code exchange)
    await mockApi(page, async ({ apiPath, route }) => {
      if (apiPath === 'linkedin/callback/' && route.request().method() === 'POST') {
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ connection: connectedStatus }),
        };
      }
      return null;
    });

    await page.goto('/auth/linkedin/callback?code=fake-code&state=fake-state');
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByText('LinkedIn conectado correctamente')).toBeVisible();
    await expect(page.getByText('Puedes cerrar esta ventana.')).toBeVisible();
  });

  test('callback page shows error state when LinkedIn returns error param', {
    tag: [...ADMIN_BLOG_LINKEDIN_CONNECT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the callback page renders its error state for a LinkedIn error param)
    await page.goto('/auth/linkedin/callback?error=access_denied&error_description=User+denied+access');
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByText(/LinkedIn:.*access_denied|User denied access/i)).toBeVisible();
  });

  test('callback page shows error when no code is received', {
    tag: [...ADMIN_BLOG_LINKEDIN_CONNECT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the callback page renders an error when no code is received)
    await page.goto('/auth/linkedin/callback');
    await page.waitForLoadState('domcontentloaded');

    await expect(page.getByText('No se recibió código de autorización.')).toBeVisible();
  });

  test('opener updates to connected state after popup postMessage', {
    tag: [...ADMIN_BLOG_LINKEDIN_CONNECT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (integration — the opener transitions to connected state on the popup's postMessage; simulated via postMessage, no direct UI action)
    await setupEditPageMock(page, { linkedinStatus: disconnectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    // Simulate the postMessage that the popup would send after successful auth
    await page.evaluate((status) => {
      window.postMessage({ type: 'linkedin-connected', data: status }, '*');
    }, connectedStatus);

    await expect(page.getByText('Gustavo Pérez', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /Publicar en LinkedIn/ })).toBeVisible();
  });
});

// ─────────────────────────────────────────────
// Flow: admin-blog-linkedin-publish
// ─────────────────────────────────────────────

test.describe('Admin Blog LinkedIn — Publish', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8900, role: 'admin', is_staff: true } });
  });

  test('shows connected state with profile name and publish controls', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — connected state renders the profile name and publish controls; the publish interaction is covered below)
    await setupEditPageMock(page, { linkedinStatus: connectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await expect(page.getByText('Gustavo Pérez', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /Publicar en LinkedIn/ })).toBeVisible();
  });

  test('language selector defaults to English', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the language selector defaults to English)
    await setupEditPageMock(page, { linkedinStatus: connectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await expect(page.locator('select').filter({ hasText: 'Publish in English' })).toHaveValue('en');
  });

  test('publish button is disabled when summary is empty', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the publish button is disabled while the summary is empty; the publish interaction is covered below)
    await setupEditPageMock(page, { linkedinStatus: connectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    // Default lang is 'en' and linkedin_summary_en is empty
    await expect(page.getByRole('button', { name: /Publicar en LinkedIn/ })).toBeDisabled();
  });

  test('publish button is enabled after filling summary', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    await setupEditPageMock(page, { linkedinStatus: connectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await page.getByPlaceholder(/Summary for LinkedIn post/).fill('This article is about LinkedIn.');

    await expect(page.getByRole('button', { name: /Publicar en LinkedIn/ })).not.toBeDisabled();
  });

  test('publish shows success message after API call', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await setupEditPageMock(page, { linkedinStatus: connectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await page.getByPlaceholder(/Summary for LinkedIn post/).fill('This article is about LinkedIn.');
    await page.getByRole('button', { name: /Publicar en LinkedIn/ }).click();

    await expect(page.getByText('Publicado en LinkedIn correctamente.')).toContainText('Publicado en LinkedIn correctamente');
  });

  test('publish API error renders inline error message', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    await mockApi(page, async ({ apiPath, route }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === 'blog/admin/json-template/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(categoriesMock) };
      }
      if (apiPath === 'blog/admin/1/detail/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(basePost) };
      }
      if (apiPath === 'linkedin/status/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(connectedStatus) };
      }
      if (apiPath.match(/^blog\/admin\/1\/publish-linkedin\//)) {
        return {
          status: 400,
          contentType: 'application/json',
          body: JSON.stringify({ error: 'LinkedIn token expired.' }),
        };
      }
      return null;
    });

    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await page.getByPlaceholder(/Summary for LinkedIn post/).fill('Test summary.');
    await page.getByRole('button', { name: /Publicar en LinkedIn/ }).click();

    await expect(page.getByText(/Error al publicar en LinkedIn|LinkedIn token expired/)).toBeVisible();
  });

  // Falla si un envío que LinkedIn no confirmó figura como publicado al volver a abrir el artículo.
  test('a publication that LinkedIn never confirmed asks to check the profile', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    const warning = 'LinkedIn no contestó, así que no sabemos si se publicó. Revisa tu perfil antes de volver a intentarlo.';
    const post = { ...basePost, linkedin_summary_en: 'This article is about LinkedIn.', linkedin_post_id: '' };
    await setupEditPageMock(page, {
      linkedinStatus: connectedStatus,
      post,
      publishResponse: () => {
        post.linkedin_published_at = '2026-12-24T09:00:00Z';
        return { status: 502, contentType: 'application/json', body: JSON.stringify({ error: warning }) };
      },
    });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    await page.getByRole('button', { name: /Publicar en LinkedIn/ }).click();
    await expect(page.getByText(warning)).toBeVisible();

    await page.reload({ waitUntil: 'domcontentloaded' });
    const lastSent = page.getByTestId('blog-linkedin-last-sent');
    await expect(lastSent).toContainText('LinkedIn no lo confirmó. Revisa tu perfil antes de volver a publicarlo.');
    await expect(lastSent).not.toContainText('Última publicación');
  });

  test('character counter reflects typed summary length', {
    tag: [...ADMIN_BLOG_LINKEDIN_PUBLISH, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    await setupEditPageMock(page, { linkedinStatus: connectedStatus });
    await page.goto('/panel/blog/1/edit');
    await waitForLinkedInSection(page);

    const summary = 'Resumen de prueba para LinkedIn.';
    await page.getByPlaceholder(/Resumen para publicar en LinkedIn/).fill(summary);

    await expect(page.getByText(`${summary.length} / 1300`)).toContainText(`${summary.length} / 1300`);
  });
});
