import { effectScope, nextTick, ref } from 'vue';
import { useClientLinkNotice } from '../../composables/useClientLinkNotice';
import { usePanelNotify } from '../../composables/usePanelNotify';

const forAna = { id: 1, slug: 'ana-vega', client_name: 'Ana Vega', client: { id: 701 } };
const forBeto = { ...forAna, client_name: 'Beto Ruiz', client: { id: 702 } };

describe('useClientLinkNotice', () => {
  const { notifications, clearAll } = usePanelNotify();
  let scope;

  /** Titles the team sees after the open record goes from one state to the other. */
  async function titlesAfter(before, after) {
    const record = ref(before);
    scope = effectScope();
    scope.run(() => useClientLinkNotice(record));
    record.value = after;
    await nextTick();
    return notifications.value.map(({ type, title }) => `${type}: ${title}`);
  }

  beforeEach(() => clearAll());

  afterEach(() => {
    scope.stop();
    clearAll();
  });

  // Falla si una propuesta abierta cambia de cliente y nadie dice que su enlace nombra al anterior.
  it.each([
    ['another client', forAna],
    ['its first client', { ...forAna, client: null }],
  ])('warns when the open record goes to %s', async (_label, before) => {
    expect(await titlesAfter(before, forBeto)).toEqual(['warning: El enlace sigue a nombre de «Ana Vega».']);
  });

  // Falla si abrir una propuesta, pasar a otra o corregir un nombre se toma por un cambio de cliente.
  it.each([
    ['the page loads it', null, forBeto],
    ['the page opens another one', { ...forAna, id: 2 }, forBeto],
    ['the name is corrected for the same client', forAna, { ...forAna, client_name: 'Ana Vega Ruiz' }],
    ['it is deleted', forAna, null],
    ['its link was made again', forAna, { ...forBeto, slug: 'beto-ruiz' }],
  ])('stays quiet when %s', async (_label, before, after) => {
    expect(await titlesAfter(before, after)).toEqual([]);
  });
});
