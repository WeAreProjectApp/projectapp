/**
 * E2E tests for admin blog post editing.
 *
 * Covers: load existing post with all new fields, edit title and save,
 * edit category/readTime, toggle featured/published, edit content_json,
 * SEO section expand, view-in-blog link, error handling.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_BLOG_EDIT } from '../helpers/flow-tags.js';

const authCheck = { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };

const existingPost = {
  id: 1,
  title_es: 'Post Existente',
  title_en: 'Existing Post',
  slug: 'post-existente',
  excerpt_es: 'Extracto ES.',
  excerpt_en: 'Excerpt EN.',
  content_es: '<p>HTML content</p>',
  content_en: '<p>HTML content EN</p>',
  content_json_es: { intro: 'Intro ES.', sections: [{ heading: 'Sec 1' }], conclusion: 'Fin.', cta: 'CTA.' },
  content_json_en: {},
  sources: [{ name: 'Source 1', url: 'https://example.com' }],
  cover_image: '',
  category: 'technology',
  read_time_minutes: 8,
  is_featured: false,
  is_published: true,
  meta_title_es: 'SEO Título ES',
  meta_title_en: 'SEO Title EN',
  meta_description_es: 'Meta desc ES.',
  meta_description_en: 'Meta desc EN.',
  published_at: '2026-03-01T12:00:00Z',
  created_at: '2026-03-01T10:00:00Z',
  updated_at: '2026-03-01T12:00:00Z',
};

const updatedPost = { ...existingPost, title_es: 'Post Actualizado' };

const categoriesMock = { _available_categories: [{ slug: 'technology', label: 'Tecnología' }, { slug: 'design', label: 'Diseño' }] };

const json = (body, status = 200) => ({ status, contentType: 'application/json', body: JSON.stringify(body) });

function setupMock(page) {
  return mockApi(page, async ({ apiPath, route }) => {
    if (apiPath === 'auth/check/') return authCheck;
    if (apiPath === 'blog/admin/json-template/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(categoriesMock) };
    }
    if (apiPath === 'blog/admin/1/detail/') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(existingPost) };
    }
    if (apiPath === 'blog/admin/1/update/' && route.request().method() === 'PATCH') {
      return { status: 200, contentType: 'application/json', body: JSON.stringify(updatedPost) };
    }
    return null;
  });
}

test.describe('Admin Blog Edit', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, { token: 'e2e-token', userAuth: { id: 8900, role: 'admin', is_staff: true } });
  });

  test('loads existing post and populates all fields', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the edit form loads and populates its fields; the edit interaction is covered by the save tests)
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    await expect(page.getByLabel('Título (ES)', { exact: true })).toHaveValue('Post Existente');
    await expect(page.getByLabel('Title (EN)', { exact: true })).toHaveValue('Existing Post');
    await expect(page.getByLabel('Slug')).toHaveValue('post-existente');
    const excerpt = page.locator('#excerpt_es-source');
    await excerpt.locator('..').getByRole('tab', { name: /^(Fuente|Source)$/ }).click();
    await expect(excerpt).toHaveValue('Extracto ES.');
    await expect(page.getByLabel('Categoría')).toHaveValue('technology');
  });

  test('edits title and saves successfully', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    await page.getByLabel('Título (ES)', { exact: true }).fill('Post Actualizado');
    await page.getByRole('button', { name: /Guardar Cambios/ }).click();

    await expect(page.getByText('Post actualizado correctamente')).toContainText('Post actualizado correctamente');
  });

  test('edits category and readTime', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    await page.getByLabel('Categoría').selectOption('design');
    await page.getByLabel('Tiempo lectura (min)').fill('12');
    await page.getByRole('button', { name: /Guardar Cambios/ }).click();

    await expect(page.getByText('Post actualizado correctamente')).toContainText('Post actualizado correctamente');
  });

  test('SEO section shows meta fields', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the SEO section renders its meta fields populated from the post)
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    await expect(page.getByLabel('Meta título (ES)')).toBeVisible();
    await expect(page.getByLabel('Meta título (ES)')).toHaveValue('SEO Título ES');
  });

  test('view-in-blog link has correct href', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the view-in-blog link renders with the post's public href)
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    const link = page.getByText('Ver en blog');
    await expect(link).toBeVisible();
    await expect(link).toHaveAttribute('href', '/blog/post-existente');
  });

  test('shows content_json_es populated in textarea', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — the content_json textarea is populated from the post)
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    const jsonTextarea = page.getByRole('group', { name: 'Español' }).getByPlaceholder('"intro"');
    await expect(jsonTextarea).toBeVisible();
    const value = await jsonTextarea.inputValue();
    expect(value).toContain('Intro ES');
  });

  test('does not save the article while its JSON content cannot be read', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    // Bug caught: an extra comma in the JSON replaces the published article with an empty one.
    const saved = [];
    page.on('request', (request) => {
      if (request.method() === 'PATCH') saved.push(request.postDataJSON().content_json_es);
    });
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');
    const jsonTextarea = page.getByRole('group', { name: 'Español' }).getByPlaceholder('"intro"');
    await expect(jsonTextarea).toHaveValue(/Intro ES/);

    await jsonTextarea.fill('{ "intro": "Intro nueva", }');
    await page.getByRole('button', { name: /Guardar Cambios/ }).click();

    await expect(page.getByText('El contenido JSON (ES) tiene un error de escritura')).toBeVisible();
    expect(saved).toEqual([]);

    await jsonTextarea.fill('{ "intro": "Intro nueva" }');
    await page.getByRole('button', { name: /Guardar Cambios/ }).click();

    await expect(page.getByText('Post actualizado correctamente')).toBeVisible();
    expect(saved).toEqual([{ intro: 'Intro nueva' }]);
  });

  // Falla si el servidor rechaza un campo y la página no dice cuál.
  test('a slug that is already taken is named, and what was typed stays', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.route('**/api/blog/admin/1/update/', (route) => route.fulfill(
      json({ slug: ['Blog Post with this slug already exists.'] }, 400),
    ));
    await page.goto('/panel/blog/1/edit');
    const slug = page.getByLabel('Slug');
    await expect(slug).toHaveValue('post-existente');

    await slug.fill('otro-post');
    await page.getByRole('button', { name: /Guardar Cambios/ }).click();

    await expect(page.getByText('No se pudo actualizar el post.')).toHaveText(
      'No se pudo actualizar el post. En «slug»: Blog Post with this slug already exists.',
    );
    await expect(slug).toHaveValue('otro-post');
  });

  // Falla si lo que se corrige mientras un guardado contesta pasa por guardado: al irse, se perdería sin preguntar.
  test('what is typed while a save is answering is still not saved', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let answer;
    const held = new Promise((resolve) => { answer = resolve; });
    await setupMock(page);
    await page.route('**/api/blog/admin/1/update/', async (route) => {
      await held;
      await route.fulfill(json(updatedPost));
    });
    await page.goto('/panel/blog/1/edit');
    const title = page.getByLabel('Título (ES)', { exact: true });
    await title.fill('Post Actualizado');
    await page.getByRole('button', { name: /Guardar Cambios/ }).click();

    await title.fill('Post Corregido');
    answer();

    await expect(page.getByText('Post actualizado correctamente')).toBeVisible();
    await expect(page.getByTestId('blog-unsaved-notice')).toContainText('Título (ES) sin guardar');
    await expect(title).toHaveValue('Post Corregido');
  });

  // Falla si, cuando no se puede leer un artículo, la pantalla ofrece un formulario vacío o el enlace del abierto antes.
  test('a post that cannot be read never shows the one opened before', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    const other = { ...existingPost, id: 2, title_es: 'Otro Post', title_en: 'Other Post', slug: 'otro-post' };
    let otherReads = 0;
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === 'blog/admin/json-template/') return json(categoriesMock);
      if (apiPath === 'blog/admin/') return json({ results: [existingPost, other], count: 2, page: 1, page_size: 15, total_pages: 1 });
      if (apiPath === 'blog/admin/1/detail/') return json(existingPost);
      if (apiPath !== 'blog/admin/2/detail/') return null;
      otherReads += 1;
      return otherReads === 1 ? json({ error: 'El servidor no pudo leer el artículo.' }, 500) : json(other);
    });

    await page.goto('/panel/blog');
    const table = page.locator('table');
    await table.getByRole('link', { name: 'Post Existente' }).click();
    await expect(page.getByLabel('Título (ES)', { exact: true })).toHaveValue('Post Existente');
    await page.getByRole('link', { name: 'Volver al blog' }).click();
    await table.getByRole('link', { name: 'Otro Post' }).click();

    await expect(page.getByText('No se pudo cargar el artículo.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Ver en blog' })).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Guardar Cambios/ })).toHaveCount(0);

    await page.getByRole('button', { name: 'Reintentar' }).click();
    await expect(page.getByLabel('Título (ES)', { exact: true })).toHaveValue('Otro Post');
  });

  // Falla si, cuando no se puede releer, no pasa nada y nadie lo dice, o se pierde lo escrito.
  test('says it and keeps what was written when the post cannot be read again', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:failure'],
  }, async ({ page }) => {
    let reads = 0;
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === 'blog/admin/json-template/') return json(categoriesMock);
      if (apiPath !== 'blog/admin/1/detail/') return null;
      reads += 1;
      return reads === 1 ? json(existingPost) : json({ error: 'El servidor no pudo leer el artículo.' }, 500);
    });

    await page.goto('/panel/blog/1/edit');
    const title = page.getByLabel('Título (ES)', { exact: true });
    await title.fill('Borrador sin guardar');
    await page.getByRole('button', { name: 'Actualizar datos' }).click();
    // «Descartar y actualizar»: la relectura falla y lo escrito, que no se guardó, tiene que seguir.
    await page.getByTestId('confirm-modal-secondary').click();

    await expect(page.getByRole('alert').filter({ hasText: 'No se pudo volver a leer el artículo' })).toBeVisible();
    await expect(title).toHaveValue('Borrador sin guardar');
  });

  // Falla si el formulario se rellena recién cuando contesta LinkedIn, y pisa lo que se escribió mientras tanto.
  test('keeps what is typed while LinkedIn is still answering after a refresh', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let statusReads = 0;
    let answerStatus;
    const held = new Promise((resolve) => { answerStatus = resolve; });
    await mockApi(page, async ({ apiPath }) => {
      if (apiPath === 'auth/check/') return authCheck;
      if (apiPath === 'blog/admin/json-template/') return json(categoriesMock);
      if (apiPath === 'blog/admin/1/detail/') return json(existingPost);
      if (apiPath !== 'linkedin/status/') return null;
      statusReads += 1;
      if (statusReads === 1) return json({ connected: false });
      await held;
      return json({ connected: true, profile_name: 'Cuenta de prueba' });
    });

    await page.goto('/panel/blog/1/edit');
    const title = page.getByLabel('Título (ES)', { exact: true });
    await expect(title).toHaveValue('Post Existente');
    await page.getByRole('button', { name: 'Actualizar datos' }).click();
    await title.fill('Escrito mientras tanto');
    answerStatus();

    await expect(page.getByText('Conectado como')).toBeVisible();
    await expect(title).toHaveValue('Escrito mientras tanto');
  });

  test('shows sources from existing post', {
    tag: [...ADMIN_BLOG_EDIT, '@role:admin', '@outcome:display'],
  }, async ({ page }) => {
    // quality: allow-no-interaction (display — existing sources render populated from the post)
    await setupMock(page);
    await page.goto('/panel/blog/1/edit');

    await expect(page.locator('input[placeholder="Nombre de la fuente"]')).toHaveValue('Source 1');
  });
});
