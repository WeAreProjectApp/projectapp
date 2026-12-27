/**
 * Runs `action` with the clock of a browser in Bogotá (UTC-5).
 *
 * jsdom takes its time zone once, as UTC, so process.env.TZ has no effect inside
 * a test. What changes here is what the local getters of Date answer.
 */
export async function withBogotaClock(instant, action) {
  const now = new Date(instant);
  const local = new Date(now.getTime() - 5 * 60 * 60 * 1000);
  jest.useFakeTimers({ now, advanceTimers: true });
  const getters = [
    jest.spyOn(Date.prototype, 'getFullYear').mockReturnValue(local.getUTCFullYear()),
    jest.spyOn(Date.prototype, 'getMonth').mockReturnValue(local.getUTCMonth()),
    jest.spyOn(Date.prototype, 'getDate').mockReturnValue(local.getUTCDate()),
  ];
  try {
    return await action();
  } finally {
    getters.forEach((getter) => getter.mockRestore());
    jest.useRealTimers();
  }
}
