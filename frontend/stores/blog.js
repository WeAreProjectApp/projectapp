import { defineStore } from 'pinia';
import { linkedInPublishError } from './services/linkedin_publish_error';
import { get_request, create_request, patch_request, delete_request } from './services/request_http';

// The last public list asked for. While somebody types, an older answer can
// arrive after a newer one, and must not replace it.
let latestPostsRequest = 0;

// The posts opened for editing one after the other: how many, and which of them is on screen.
let asked = 0;
let shown = 0;

/** Show what a change left, unless another post was opened meanwhile: the answer can take seconds. */
function showSaved(store, data) {
  if (!store.currentPost || store.currentPost.id === data.id) store.currentPost = data;
}

// The reading that turned `isLoading` on last, by store. Only that one turns it off: what a screen
// left behind had asked for does not mean that the one shown now has arrived.
const loadings = new WeakMap();

function startLoading(store) {
  const loading = {};
  loadings.set(store, loading);
  store.isLoading = true;
  return loading;
}

function stopLoading(store, loading) {
  if (loadings.get(store) === loading) store.isLoading = false;
}

export const useBlogStore = defineStore('blog', {
  /**
   * State of the Blog store.
   *
   * Properties:
   * - posts (Array): List of blog posts.
   * - filters (Object): What the public list on screen was narrowed by.
   * - publishedCategories (Array): Categories of every published post.
   * - currentPost (Object|null): Currently viewed/edited post.
   * - isLoading (Boolean): Whether a fetch operation is in progress.
   * - isUpdating (Boolean): Whether a mutation operation is in progress.
   * - error (String|null): Last error message.
   */
  state: () => ({
    posts: [],
    filters: { search: '', category: '' },
    publishedCategories: [],
    currentPost: null,
    availableCategories: [],
    pagination: { count: 0, page: 1, pageSize: 6, totalPages: 1 },
    adminPagination: { count: 0, page: 1, pageSize: 15, totalPages: 1 },
    calendarPosts: [],
    isLoading: false,
    isUpdating: false,
    error: null,
  }),

  getters: {
    /**
     * featuredPost: Post explicitly marked as featured, or the most recent.
     */
    featuredPost: (state) => {
      const pinned = state.posts.find((p) => p.is_featured);
      return pinned || state.posts[0] || null;
    },

    /**
     * otherPosts: All posts except the featured one.
     */
    otherPosts(state) {
      const featured = this.featuredPost;
      if (!featured) return state.posts;
      return state.posts.filter((p) => p.id !== featured.id);
    },

    /**
     * categories: Those of every published post, or, until the server says
     * them, the unique values of the post list.
     */
    categories: (state) => {
      if (state.publishedCategories.length) return state.publishedCategories;
      const cats = new Set();
      state.posts.forEach((p) => { if (p.category) cats.add(p.category); });
      return [...cats].sort();
    },

    /**
     * getPostById: Find a post in the list by its ID.
     */
    getPostById: (state) => (id) =>
      state.posts.find((p) => p.id === id),
  },

  actions: {
    // -----------------------------------------------------------------
    // Public
    // -----------------------------------------------------------------

    /**
     * fetchPosts: List the published blog posts, all of them or a search.
     * @param {string} lang - Language code ('es' or 'en').
     * @param {number} page - Page number.
     * @param {number} pageSize - Items per page.
     * @param {Object} filters - Optional `search` text and `category` slug.
     */
    async fetchPosts(lang = 'es', page = 1, pageSize = 6, { search = '', category = '' } = {}) {
      latestPostsRequest += 1;
      const request = latestPostsRequest;
      const loading = startLoading(this);
      this.error = null;
      const params = new URLSearchParams({ lang, page, page_size: pageSize });
      if (search) params.set('search', search);
      if (category) params.set('category', category);
      try {
        const response = await get_request(`blog/?${params}`);
        if (request !== latestPostsRequest) return { success: false, superseded: true };
        const data = response.data;
        this.posts = data.results || data;
        this.filters = { search, category };
        this.publishedCategories = data.categories || [];
        this.pagination = {
          count: data.count || this.posts.length,
          page: data.page || 1,
          pageSize: data.page_size || pageSize,
          totalPages: data.total_pages || 1,
        };
        return { success: true };
      } catch (error) {
        if (request !== latestPostsRequest) return { success: false, superseded: true };
        this.error = 'fetch_failed';
        console.error('Error fetching blog posts:', error);
        return { success: false };
      /* c8 ignore next 3 */
      } finally {
        stopLoading(this, loading);
      }
    },

    /**
     * fetchPost: Retrieve a single published blog post by slug.
     * @param {string} slug - Post slug.
     * @param {string} lang - Language code ('es' or 'en').
     */
    async fetchPost(slug, lang = 'es') {
      const loading = startLoading(this);
      this.error = null;
      try {
        const response = await get_request(`blog/${slug}/?lang=${lang}`);
        this.currentPost = response.data;
        return { success: true, data: response.data };
      } catch (error) {
        const status = error.response?.status;
        if (status === 404) {
          this.error = 'not_found';
        } else {
          this.error = 'unknown';
        }
        return { success: false, error: this.error, status };
      /* c8 ignore next 3 */
      } finally {
        stopLoading(this, loading);
      }
    },

    // -----------------------------------------------------------------
    // Admin
    // -----------------------------------------------------------------

    /**
     * fetchAdminPosts: List all blog posts (including drafts) for admin.
     * @param {number} page - Page number.
     * @param {number} pageSize - Items per page.
     */
    async fetchAdminPosts(page = 1, pageSize = 15) {
      const loading = startLoading(this);
      this.error = null;
      try {
        const response = await get_request(`blog/admin/?page=${page}&page_size=${pageSize}`);
        const data = response.data;
        this.posts = data.results || data;
        this.adminPagination = {
          count: data.count || this.posts.length,
          page: data.page || 1,
          pageSize: data.page_size || pageSize,
          totalPages: data.total_pages || 1,
        };
        return { success: true };
      } catch (error) {
        this.error = 'fetch_failed';
        console.error('Error fetching admin blog posts:', error);
        return { success: false };
      /* c8 ignore next 3 */
      } finally {
        stopLoading(this, loading);
      }
    },

    /**
     * fetchAdminPost: Retrieve full post detail for admin editing. The answer of
     * a post left behind is returned, but not shown.
     * @param {number} id - Post ID.
     */
    async fetchAdminPost(id) {
      asked += 1;
      const opening = asked;
      const loading = startLoading(this);
      this.error = null;
      try {
        const response = await get_request(`blog/admin/${id}/detail/`);
        if (opening >= shown) {
          shown = opening;
          this.currentPost = response.data;
        }
        return { success: true, data: response.data };
      } catch (error) {
        this.error = 'fetch_failed';
        console.error('Error fetching blog post:', error);
        return { success: false, status: error.response?.status };
      /* c8 ignore next 3 */
      } finally {
        stopLoading(this, loading);
      }
    },

    /**
     * createPost: Create a new blog post.
     * @param {object} payload - Post data.
     */
    async createPost(payload) {
      this.isUpdating = true;
      this.error = null;
      try {
        const response = await create_request('blog/admin/create/', payload);
        this.currentPost = response.data;
        return { success: true, data: response.data };
      } catch (error) {
        this.error = 'create_failed';
        console.error('Error creating blog post:', error);
        return { success: false, errors: error.response?.data };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },

    /**
     * updatePost: Update a blog post's fields.
     * @param {number} id - Post ID.
     * @param {object} payload - Fields to update.
     */
    async updatePost(id, payload) {
      this.isUpdating = true;
      this.error = null;
      try {
        const response = await patch_request(`blog/admin/${id}/update/`, payload);
        showSaved(this, response.data);
        return { success: true, data: response.data };
      } catch (error) {
        this.error = 'update_failed';
        console.error('Error updating blog post:', error);
        return { success: false, errors: error.response?.data };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },

    /**
     * deletePost: Delete a blog post.
     * @param {number} id - Post ID.
     */
    async deletePost(id) {
      this.isUpdating = true;
      this.error = null;
      try {
        await delete_request(`blog/admin/${id}/delete/`);
        this.posts = this.posts.filter((p) => p.id !== id);
        if (this.currentPost?.id === id) {
          this.currentPost = null;
        }
        return { success: true };
      } catch (error) {
        this.error = 'delete_failed';
        console.error('Error deleting blog post:', error);
        return { success: false };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },

    /**
     * createPostFromJSON: Create a blog post from a full JSON payload.
     * @param {object} payload - Full blog JSON including content_json.
     */
    async createPostFromJSON(payload) {
      this.isUpdating = true;
      this.error = null;
      try {
        const response = await create_request('blog/admin/create-from-json/', payload);
        this.currentPost = response.data;
        return { success: true, data: response.data };
      } catch (error) {
        this.error = 'create_failed';
        console.error('Error creating blog post from JSON:', error);
        return { success: false, errors: error.response?.data };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },

    /**
     * uploadCoverImage: Upload a cover image file for a blog post.
     * @param {number} id - Post ID.
     * @param {File} file - Image file to upload.
     */
    async uploadCoverImage(id, file) {
      this.isUpdating = true;
      this.error = null;
      try {
        const formData = new FormData();
        formData.append('cover_image', file);
        const csrfToken = document.cookie
          .split('; ')
          .find((c) => c.startsWith('csrftoken='))
          ?.split('=')[1] || '';
        const response = await fetch(`/api/blog/admin/${id}/upload-cover/`, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken },
          body: formData,
        });
        if (!response.ok) throw new Error('Upload failed');
        const data = await response.json();
        showSaved(this, data);
        return { success: true, data };
      } catch (error) {
        this.error = 'upload_failed';
        console.error('Error uploading cover image:', error);
        return { success: false };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },

    /**
     * duplicatePost: Create a deep copy of a blog post as a new draft.
     * @param {number} id - Post ID to duplicate.
     */
    async duplicatePost(id) {
      this.isUpdating = true;
      this.error = null;
      try {
        const response = await create_request(`blog/admin/${id}/duplicate/`, {});
        this.posts.unshift(response.data);
        return { success: true, data: response.data };
      } catch (error) {
        this.error = 'duplicate_failed';
        console.error('Error duplicating blog post:', error);
        return { success: false };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },

    /**
     * fetchCalendarPosts: Fetch blog posts for calendar display within a date range.
     * @param {string} start - YYYY-MM-DD start date.
     * @param {string} end - YYYY-MM-DD end date.
     */
    async fetchCalendarPosts(start, end) {
      try {
        const response = await get_request(`blog/admin/calendar/?start=${start}&end=${end}`);
        this.calendarPosts = response.data;
        return { success: true, data: response.data };
      } catch (error) {
        console.error('Error fetching calendar posts:', error);
        return { success: false, data: [] };
      }
    },

    /**
     * fetchCategories: Fetch available categories from the JSON template endpoint.
     */
    async fetchCategories() {
      try {
        const response = await get_request('blog/admin/json-template/');
        this.availableCategories = response.data._available_categories || [];
        return { success: true };
      } catch (error) {
        console.error('Error fetching blog categories:', error);
        return { success: false };
      }
    },

    /**
     * downloadJSONTemplate: Fetch the blog JSON template from the API.
     */
    async downloadJSONTemplate() {
      try {
        const response = await get_request('blog/admin/json-template/');
        return { success: true, data: response.data };
      } catch (error) {
        console.error('Error downloading blog JSON template:', error);
        return { success: false };
      }
    },

    // -----------------------------------------------------------------
    // LinkedIn integration
    // (OAuth/status actions live in stores/linkedin.js — useLinkedInStore)
    // -----------------------------------------------------------------

    /**
     * publishToLinkedIn: Publish a blog post summary to LinkedIn.
     * @param {number} postId - Blog post ID.
     * @param {string} lang - Language for the summary ('es' or 'en').
     */
    async publishToLinkedIn(postId, lang = 'es') {
      this.isUpdating = true;
      try {
        const response = await create_request(`blog/admin/${postId}/publish-linkedin/`, { lang });
        return { success: true, data: response.data };
      } catch (error) {
        console.error('Error publishing to LinkedIn:', error);
        return { success: false, error: linkedInPublishError(error) };
      /* c8 ignore next 3 */
      } finally {
        this.isUpdating = false;
      }
    },
  },
});
