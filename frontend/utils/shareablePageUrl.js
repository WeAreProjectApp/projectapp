/**
 * Address of this page to send to a client. The mark of the internal preview
 * stays out: with it, the client's visit is never counted, and a proposal shows
 * the team's banner.
 */
export function shareablePageUrl() {
  const url = new URL(window.location.href);
  url.searchParams.delete('preview');
  return url.toString();
}
