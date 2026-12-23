/**
 * Guard test: a filter that narrows an accounting list must travel with its
 * export. The page filters in the browser and the file is built by the server,
 * so a filter missing from the mapping brings rows that the screen hides.
 */
const fs = require('fs');
const path = require('path');
const { RELATION_EXPORT_PARAMS } = require('../../utils/accountingExportParams');

const PAGES_DIR = path.resolve(__dirname, '../../pages/panel/accounting');

/** Keys of the object literal between `start` and `end`, with its spread resolved. */
function keysOf(source, start, end) {
  const from = source.indexOf(start) + start.length;
  const body = source.slice(from, source.indexOf(end, from));
  const keys = [...body.matchAll(/^\s*(\w+):/gm)].map(([, key]) => key);
  return body.includes('...RELATION_EXPORT_PARAMS') ? [...keys, ...Object.keys(RELATION_EXPORT_PARAMS)] : keys;
}

const pages = fs.readdirSync(PAGES_DIR)
  .filter((name) => name.endsWith('.vue'))
  .map((name) => ({ name, source: fs.readFileSync(path.join(PAGES_DIR, name), 'utf8') }))
  .filter(({ source }) => source.includes('const EXPORT_MAPPING = {'))
  .map(({ name, source }) => ({
    name,
    filters: keysOf(source, '\n  defaults: {', '\n  },'),
    exported: keysOf(source, 'const EXPORT_MAPPING = {', '\n};'),
  }));

describe('accounting exports', () => {
  it('reads the filters of the seven lists that can be exported', () => {
    expect(pages.map(({ name }) => name)).toEqual([
      'ads.vue', 'cards.vue', 'expenses.vue', 'hostings.vue', 'incomes.vue', 'pocket.vue', 'recurring.vue',
    ]);
    expect(pages.filter(({ filters }) => filters.length < 5)).toEqual([]);
  });

  // Bug caught: a filter is added to a list and its file keeps bringing the rows that the screen hides.
  it.each(pages)('$name sends every filter to its export', ({ filters, exported }) => {
    expect(filters.filter((key) => !exported.includes(key))).toEqual([]);
  });
});
