// The private word counts only right after the language, in any letter case: that is how the router reads a path.
const PRIVATE_ROUTE = /^\/(?:[a-z]{2}-[a-z]{2}\/)?(?:panel|platform|proposals?|diagnostics?|secure-links?|auth|additional-modules\/share)(?:\/|$)/i

/** Pages of the team or of one client. The rest of the site is public. */
export const isPrivateRoute = (path) => PRIVATE_ROUTE.test(path)
