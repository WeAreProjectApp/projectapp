import { watch } from 'vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { clientLinkNotice } from '~/utils/clientLink';

/**
 * Tell the team when the open proposal or diagnostic goes to another client and
 * its link still names the one before.
 *
 * It follows the record instead of each save, because several of them can move
 * it: the client, the general data and the JSON.
 *
 * @param {import('vue').Ref<object|null>|(() => object|null)} record The open record, as the store has it.
 */
export function useClientLinkNotice(record) {
  const notify = usePanelNotify();
  watch(record, (current, before) => {
    const isSameRecord = Boolean(current && before) && current.id === before.id;
    if (!isSameRecord || current.client?.id === before.client?.id) return;
    const notice = clientLinkNotice(current, before.client_name);
    if (notice) notify.warning(notice);
  });
}
