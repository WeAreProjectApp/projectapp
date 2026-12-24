/**
 * Client fields of a proposal that does not exist yet.
 *
 * Without `client_id` the server files the proposal under whoever owns
 * `client_email`. An address left behind by a client picked before would put
 * the new proposal in that client's name, so leaving a pick undoes it.
 */
export function useNewProposalClient(form) {
  // Per field: what the form had before the pick, and what the pick wrote.
  let picked = [];

  function undoPick() {
    picked.forEach(({ field, before, written }) => {
      // A value typed over the picked one belongs to whoever typed it.
      if (form[field] === written) form[field] = before;
    });
    picked = [];
  }

  function pickClient(client) {
    // Clearing the picker already released the id through its v-model.
    if (!client) return;
    undoPick();
    const values = {
      client_name: client.name || form.client_name,
      client_email: client.is_email_placeholder ? '' : client.email || '',
      client_phone: client.phone || form.client_phone,
      client_company: client.company || form.client_company,
    };
    picked = Object.entries(values)
      .map(([field, written]) => ({ field, before: form[field], written }));
    Object.assign(form, values, { client_id: client.id });
  }

  /** «Crear nuevo» in the picker. */
  function startNewClient(typedName) {
    undoPick();
    form.client_id = null;
    if (typedName) form.client_name = typedName;
  }

  /** The JSON on screen is now about someone else: keep nothing of the previous one. */
  function resetClient(name) {
    picked = [];
    Object.assign(form, {
      client_id: null, client_name: name, client_email: '', client_phone: '', client_company: '',
    });
  }

  return { pickClient, startNewClient, resetClient };
}
