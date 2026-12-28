/**
 * Contact fields a proposal or a diagnostic shows for the client picked for it.
 *
 * What that client lacks comes back blank, and so does everything when nobody
 * is picked. Keeping the previous value would put the data of one client under
 * another, and saving can write it in the record of the new one.
 */
export function clientContactFields(client) {
  const { name, email, phone, company, is_email_placeholder: madeUpEmail } = client || {};
  return {
    client_name: name || '',
    // Empty is friendlier than a made-up address; the badge already signals it.
    client_email: madeUpEmail ? '' : email || '',
    client_phone: phone || '',
    client_company: company || '',
  };
}

// `UserProfile.PLACEHOLDER_EMAIL_DOMAIN` in the server, which sends nothing to it.
const MADE_UP_EMAIL_DOMAIN = '@temp.example.com';

/** The address, as long as mail can reach it: one made up for a client without email counts as none. */
export function sendableEmail(email) {
  return !email || email.endsWith(MADE_UP_EMAIL_DOMAIN) ? '' : email;
}
