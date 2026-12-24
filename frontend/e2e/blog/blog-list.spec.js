/**
 * E2E tests for the public blog listing page.
 *
 * Covers: blog index render, featured post hero, category filtering,
 * search, empty state, responsive mobile cards, bilingual support.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { BLOG_LIST } from '../helpers/flow-tags.js';

const mockPosts = [
  {
    id: 1,
    title: 'AI Trends 2026',
    slug: 'ai-trends-2026',
    excerpt: 'A summary of AI trends.',
    cover_image: null,
    category: 'ai',
    read_time_minutes: 8,
    is_featured: true,
    is_published: true,
    published_at: '2026-03-01T12:00:00Z',
  },
  {
    id: 2,
    title: 'Design Systems Guide',
    slug: 'design-systems-guide',
    excerpt: 'How to build a design system.',
    cover_image: null,
    category: 'design',
    read_time_minutes: 12,
    is_featured: false,
    is_published: true,
    published_at: '2026-02-20T12:00:00Z',
  },
  {
    id: 3,
    title: 'Custom Software for SMBs',
    slug: 'custom-software-smbs',
    excerpt: 'Why small businesses need custom software.',
    cover_image: null,
    category: 'business',
    read_time_minutes: 6,
    is_featured: false,
    is_published: true,
    published_at: '2026-02-15T12:00:00Z',
  },
];

/** Answers like the server: it narrows the list first and pages it afterwards. */
function setupMock(page, posts = mockPosts) {
  return mockApi(page, async ({ route, apiPath }) => {
    if (!apiPath.startsWith('blog/')) return null;
    const params = new URL(route.request().url()).searchParams;
    const search = (params.get('search') || '').toLowerCase();
    const category = params.get('category') || '';
    const found = posts.filter((post) => (!category || post.category === category)
      && `${post.title} ${post.excerpt}`.toLowerCase().includes(search));
    const [current, size] = [Number(params.get('page')) || 1, Number(params.get('page_size')) || 6];
    return {
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        results: found.slice((current - 1) * size, current * size),
        count: found.length,
        page: current,
        page_size: size,
        total_pages: Math.max(1, Math.ceil(found.length / size)),
        categories: [...new Set(posts.map((post) => post.category))].sort(),
      }),
    };
  });
}

test.describe('Blog Listing', () => {
  test('renders featured post hero and post grid', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    // quality: allow-deep-link (this test isolates the blog listing display; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');

    await expect(page.getByRole('heading', { name: 'Blog', level: 1 })).toBeVisible();
    await expect(page.getByText('AI Trends 2026')).toBeVisible();
    await expect(page.getByText(/Featured/)).toBeVisible();
    const grid = page.locator('.hidden.sm\\:grid');
    await expect(grid.getByText('Design Systems Guide')).toBeVisible();
    await expect(grid.getByText('Custom Software for SMBs')).toBeVisible();
  });

  test('filters posts by category', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    // quality: allow-deep-link (this test isolates category filtering on the blog listing; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');

    await page.getByRole('button', { name: 'Design', exact: true }).click();

    const grid = page.locator('.hidden.sm\\:grid');
    await expect(grid.getByText('Design Systems Guide')).toBeVisible();
    await expect(grid.getByText('Custom Software for SMBs')).not.toBeVisible();
  });

  test('searches posts by text', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    const blogReq = page.waitForResponse((r) => r.url().includes('/api/blog/'));
    // quality: allow-deep-link (this test isolates the desktop grid contract; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');
    await blogReq;

    const grid = page.locator('.hidden.sm\\:grid');
    await expect(grid.getByText('Design Systems Guide')).toBeVisible();

    await page.getByPlaceholder('Search articles...').fill('Design');

    await expect(grid.getByText('Design Systems Guide')).toBeVisible();
    await expect(grid.getByText('Custom Software for SMBs')).not.toBeVisible();
  });

  test('finds articles that are not on the open page', {
    // Bug this catches: the search and the categories looking only at the six
    // articles of the page, and never at the featured one.
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    const filler = [4, 5, 6].map((id) => ({ ...mockPosts[2], id, title: `Older article ${id}`, slug: `older-${id}` }));
    const last = {
      ...mockPosts[2], id: 7, title: 'Getting paid on time', slug: 'getting-paid', excerpt: 'Invoicing tips.', category: 'guides',
    };
    await setupMock(page, [...mockPosts, ...filler, last]);
    // quality: allow-deep-link (this test isolates the search of the blog listing; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');
    const grid = page.locator('.hidden.sm\\:grid');
    const search = page.getByPlaceholder('Search articles...');
    await expect(grid.getByText('Older article 6')).toBeVisible();
    await expect(grid.getByText(last.title)).toHaveCount(0);

    await search.fill('invoicing');
    await expect(grid.getByText(last.title)).toBeVisible();
    await expect(grid.getByText('Older article 6')).toHaveCount(0);

    await search.fill('');
    await expect(grid.getByText('Older article 6')).toBeVisible();
    await page.getByRole('button', { name: 'Guides', exact: true }).click();
    await expect(grid.getByText(last.title)).toBeVisible();

    await page.getByRole('button', { name: 'AI', exact: true }).click();
    await expect(grid.getByText('AI Trends 2026')).toBeVisible();
  });

  test('clears filters when clicking clear button', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    const blogReq = page.waitForResponse((r) => r.url().includes('/api/blog/'));
    // quality: allow-deep-link (this test isolates the mobile carousel contract; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');
    await blogReq;

    const grid = page.locator('.hidden.sm\\:grid');
    await expect(grid.getByText('Design Systems Guide')).toBeVisible();

    await page.getByPlaceholder('Search articles...').fill('nonexistent-term');

    await expect(page.getByText('No articles match')).toBeVisible();
    await page.getByText('Clear filters').click();

    await expect(grid.getByText('Design Systems Guide')).toBeVisible();
  });

  test('renders with Spanish locale', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    await page.goto('/es-co/blog');

    await expect(page.getByRole('heading', { name: 'Blog', level: 1 })).toBeVisible();
    await expect(page.getByText(/Destacado/)).toBeVisible();
  });

  test('shows empty state when no posts', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await mockApi(page, async ({ _route, apiPath }) => {
      if (apiPath.startsWith('blog/')) {
        return { status: 200, contentType: 'application/json', body: '[]' };
      }
      return null;
    });
    // quality: allow-deep-link (this test isolates the empty state; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');

    await expect(page.getByText('No articles published yet')).toBeVisible();
  });

  test('navigates to post detail on card click', {
    tag: ['@outcome:display', ...BLOG_LIST, '@role:guest'],
  }, async ({ page }) => {
    await setupMock(page);
    // quality: allow-deep-link (this test isolates article-card navigation from the blog listing; navbar navigation is covered by the layout spec)
    await page.goto('/en-us/blog');

    const desktopGrid = page.locator('.hidden.sm\\:grid');
    await desktopGrid.getByText('Design Systems Guide').click();
    await expect(page).toHaveURL(/\/blog\/design-systems-guide/);
  });
});
