/**
 * Only the server can say that a session is over, with a 401 or a 403, as in the admin panel. A dropped connection, a
 * server that is restarting or one that asks to slow down say nothing about it.
 */
export function endsPlatformSession(error) {
  const status = error?.response?.status
  return status === 401 || status === 403
}
