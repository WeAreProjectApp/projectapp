/** UI affordance only: the API independently verifies this signed JWT claim. */
const claims = token => JSON.parse(atob(token.split('.')[1].replaceAll('-', '+').replaceAll('_', '/')))

export function hasPersonalPlatformSession(token) {
  try { return !claims(token).impersonated_by } catch { return false }
}

/** Somebody of the team is looking as this client. A token that cannot be read is not one of these. */
export function isBorrowedPlatformSession(token) {
  try { return Boolean(claims(token).impersonated_by) } catch { return false }
}
