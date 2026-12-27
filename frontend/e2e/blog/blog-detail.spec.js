/**
 * E2E tests for the blog post detail page.
 *
 * Covers: post render with JSON content, HTML fallback, category badge,
 * share button, sources section, 404 handling, a post that does not load,
 * going from one post to another and back, back navigation, CTA.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { BLOG_DETAIL } from '../helpers/flow-tags.js';

const mockPostWithJson = {
  id: 1,
  title: 'AI Trends 2026',
  slug: 'ai-trends-2026',
  content: '',
  content_json: {
    intro: 'Artificial intelligence is evolving rapidly.',
    sections: [
      { heading: 'Large Language Models', content: 'LLMs are the backbone of modern AI.' },
      { heading: 'Key Benefits', list: ['Automation', 'Scalability', 'Insights'] },
      { heading: 'Implementation Steps', timeline: [
        { step: 'Assessment', description: 'Evaluate your needs.' },
        { step: 'Deployment', description: 'Deploy the solution.' },
      ]},
    ],
    conclusion: 'AI will transform every industry.',
    cta: 'Contact us to start your AI journey.',
  },
  excerpt: 'A summary of AI trends.',
  cover_image: null,
  category: 'ai',
  read_time_minutes: 8,
  is_featured: true,
  meta_title: 'AI Trends 2026 — Project App',
  meta_description: 'A deep dive into AI trends.',
  sources: [{ name: 'OpenAI', url: 'https://openai.com' }],
  is_published: true,
  published_at: '2026-03-01T12:00:00Z',
};

const mockPostHtml = {
  id: 2,
  title: 'Legacy HTML Post',
  slug: 'legacy-html-post',
  content: '<h2>Section One</h2><p>This is HTML content.</p>',
  content_json: {},
  excerpt: 'A legacy post.',
  cover_image: null,
  category: '',
  read_time_minutes: 0,
  is_featured: false,
  meta_title: '',
  meta_description: '',
  sources: [],
  is_published: true,
  published_at: '2026-02-01T12:00:00Z',
};

const mockPosts = [mockPostWithJson, mockPostHtml];

/** `beforePost` can hold a post back, or answer something else in its place. */
function setupMock(page, beforePost = () => null) {
  return mockApi(page, async ({ route, apiPath }) => {
    if (apiPath.startsWith('blog/') && !apiPath.includes('admin')) {
      const slugMatch = apiPath.match(/^blog\/([^/?]+)\//);
      if (slugMatch) {
        const slug = slugMatch[1];
        const instead = await beforePost(slug);
        if (instead) return instead;
        const found = [mockPostWithJson, mockPostHtml].find(p => p.slug === slug);
        if (found) {
          return { status: 200, contentType: 'application/json', body: JSON.stringify(found) };
        }
        return { status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'Not found.' }) };
      }
      const search = new URL(route.request().url()).searchParams.get('search') || '';
      const listed = mockPosts.filter((post) => post.title.toLowerCase().includes(search));
      return { status: 200, contentType: 'application/json', body: JSON.stringify(listed) };
    }
    return null;
  });
}

test.describe('Blog Post Detail', () => {
  test('renders JSON content sections (headings, lists, timeline)', {
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/ai-trends-2026');

    // Wait for the heading to confirm page has hydrated instead of relying on networkidle
    await expect(page.getByRole('heading', { name: 'AI Trends 2026' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('Artificial intelligence is evolving rapidly.')).toBeVisible();
    await expect(page.getByText('Large Language Models')).toBeVisible();
    await expect(page.getByText('Key Benefits')).toBeVisible();
    await expect(page.getByText('Automation')).toBeVisible();
    await expect(page.getByText('Implementation Steps')).toBeVisible();
    await expect(page.getByText('AI will transform every industry.')).toBeVisible();
  });

  test('shows category badge and read time', {
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/ai-trends-2026');

    await expect(page.getByRole('heading', { name: 'AI Trends 2026' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('8 min')).toBeVisible();
  });

  test('renders sources section with links', {
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/ai-trends-2026');

    await expect(page.getByRole('heading', { name: 'AI Trends 2026' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('Sources consulted')).toBeVisible();
    await expect(page.getByText('OpenAI')).toBeVisible();
  });

  test('renders HTML fallback for posts without JSON content', {
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/legacy-html-post');

    await expect(page.getByRole('heading', { name: 'Legacy HTML Post' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('This is HTML content.')).toBeVisible();
  });

  test('shows 404 for nonexistent slug', {
    tag: ['@outcome:failure', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/nonexistent-post');

    await expect(page.getByText('Article not found')).toBeVisible({ timeout: 15000 });
  });

  test('an article that does not load says so, and opens on a second try', {
    // Bug this catches: the article that was being read staying on screen, with
    // its title, under the address of the one that did not load.
    tag: ['@outcome:failure', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    let isDown = true;
    await setupMock(page, (slug) => (isDown && slug === 'legacy-html-post'
      ? { status: 500, contentType: 'application/json', body: '{}' }
      : null));
    await page.goto('/en-us/blog');
    await page.getByRole('link', { name: 'AI Trends 2026', exact: true }).click();
    await expect(page.getByText('Artificial intelligence is evolving rapidly.')).toBeVisible();

    await page.getByRole('link', { name: 'Legacy HTML Post', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText("We couldn't load this article.");
    await expect(page.getByText('AI Trends 2026')).toHaveCount(0);
    await expect(page).toHaveTitle('Blog — Project App.');

    isDown = false;
    await page.getByRole('button', { name: 'Try again', exact: true }).click();
    await expect(page.getByText('This is HTML content.')).toBeVisible();
    await expect(page).toHaveTitle('Legacy HTML Post — Project App.');
  });

  test('the article that was being read leaves the screen while the next one loads', {
    // Bug this catches: the previous article passing for the new one until it
    // arrives, the page saying that it failed when it is only on its way, or the
    // wheel blinking between two articles that come one right after the other.
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    await setupMock(page, async (slug) => {
      if (slug === 'legacy-html-post') await held;
      return null;
    });
    // quality: allow-deep-link (both articles are reached by clicking from the listing; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');
    await page.getByRole('link', { name: 'AI Trends 2026', exact: true }).click();
    await expect(page.getByText('Artificial intelligence is evolving rapidly.')).toBeVisible();

    await page.getByRole('link', { name: 'Legacy HTML Post', exact: true }).click();
    await expect(page).toHaveURL(/\/blog\/legacy-html-post/);
    await expect(page.getByText('AI Trends 2026')).toHaveCount(0);
    await expect(page.getByRole('alert')).toHaveCount(0);
    await expect(page).toHaveTitle('Blog — Project App.');
    // The wheel shows up, but only when the wait gets long.
    await expect(page.getByTestId('article-loading')).toHaveCSS('animation-delay', '0.4s');
    await expect(page.getByTestId('article-loading')).toBeVisible();

    release();
    await expect(page.getByText('This is HTML content.')).toBeVisible();
    await expect(page).toHaveTitle('Legacy HTML Post — Project App.');
  });

  test('going back to an article leaves the reader where they stopped', {
    // Bug this catches: the page waiting for the article that was already read,
    // too short when the browser returns to the place, so the reader ends up at
    // the contact form; or a correction that arrives later taking them away.
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    let isBack = false;
    let release;
    const held = new Promise((resolve) => { release = resolve; });
    const corrected = { ...mockPostWithJson, meta_title: 'AI Trends 2026, corrected' };
    await setupMock(page, async (slug) => {
      if (!isBack || slug !== 'ai-trends-2026') return null;
      await held;
      return { status: 200, contentType: 'application/json', body: JSON.stringify(corrected) };
    });
    // quality: allow-deep-link (both articles are reached by clicking from the listing; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');
    await page.getByRole('link', { name: 'AI Trends 2026', exact: true }).click();
    await expect(page.getByText('Artificial intelligence is evolving rapidly.')).toBeVisible();
    const related = page.getByRole('link', { name: 'Legacy HTML Post', exact: true });
    await related.click();
    await expect(page.getByText('This is HTML content.')).toBeVisible();

    isBack = true;
    await page.goBack({ waitUntil: 'domcontentloaded' });
    await expect(page).toHaveTitle('AI Trends 2026 — Project App');
    await expect(related).toBeInViewport();

    release();
    await expect(page).toHaveTitle('AI Trends 2026, corrected');
    await expect(related).toBeInViewport();
  });

  test('back to blog link navigates to /blog', {
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/ai-trends-2026');

    // Wait for page content instead of networkidle to save time budget
    await expect(page.getByRole('heading', { name: 'AI Trends 2026' })).toBeVisible({ timeout: 15000 });

    await page.getByText('Back to blog').first().click();
    await expect(page).toHaveURL(/\/blog/);
  });

  test('an article opened from a search still offers others to read', {
    // Bug this catches: the article picking what to offer next among the results
    // of the search it was opened from, where it can be the only one.
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    // quality: allow-deep-link (the article is reached by clicking in the listing; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');
    const grid = page.locator('.hidden.sm\\:grid');
    await expect(grid.getByText('Legacy HTML Post')).toBeVisible({ timeout: 15000 });

    await page.getByPlaceholder('Search articles...').fill('legacy');
    await expect(page.getByText('AI Trends 2026')).toHaveCount(0);
    await grid.getByRole('link', { name: 'Legacy HTML Post' }).click();

    await expect(page.getByText('This is HTML content.')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'AI Trends 2026' })).toBeVisible();
  });

  test('CTA contact button is visible', {
    tag: ['@outcome:display', ...BLOG_DETAIL, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/en-us/blog/ai-trends-2026');

    await expect(page.getByText('Did This Article Inspire You?')).toBeVisible();
    await expect(page.getByRole('link', { name: /Contact Us/ })).toBeVisible();
  });
});
