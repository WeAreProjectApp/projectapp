/**
 * Contact fields a proposal or a diagnostic shows for the client picked for it.
 *
 * What that client lacks comes back blank. Keeping the previous value would put
 * the data of one client under another, and saving can write it in the record
 * of the new one.
 */
export function clientContactFields(client) {
  return {
    client_name: client.name || '',
    // Empty is friendlier than a made-up address; the badge already signals it.
    client_email: client.is_email_placeholder ? '' : client.email || '',
    client_phone: client.phone || '',
    client_company: client.company || '',
  };
}
