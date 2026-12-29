import { expect } from './test.js';

export async function expectChosenLocale(page, locale) {
  await expect.poll(async () => {
    const cookies = await page.context().cookies();
    return cookies.find(({ name }) => name === 'chosen_locale')?.value;
  }).toBe(locale);
}
