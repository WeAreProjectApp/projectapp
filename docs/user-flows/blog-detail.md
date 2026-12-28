### FLOW: `blog-detail`

- **Module:** blog
- **Role:** guest
- **Priority:** P2
- **Routes:** `/blog/:slug`, `/en-us/blog/:slug`, `/es-co/blog/:slug`
- **Description:** Read a single blog post with bilingual content.
- **Steps:**
  1. User clicks a blog post from the listing.
  2. Blog post detail loads from API (`GET /api/blog/:slug/?lang=es|en`).
  3. Post content renders with title, content, sources.
  4. Navigation back to blog listing is available.
- **Branches:**
  - [Branch A — Post not found] 404 page or error message displays.
  - [Branch B — Post could not be loaded] The page asks once more on its own; if that fails too, it says so and offers to try again. The post that was read before is never shown in its place, nor while the new one loads.
  - [Branch C — Back to a post already read] It shows at once and the reader is left where they stopped. It is asked for again in the background: a correction takes its place, and a post that no longer exists is reported as not found.
- **Coverage:** ✅ Covered
- **E2E Spec:** `e2e/blog/blog-detail.spec.js`
