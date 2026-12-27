/**
 * E2E tests for reassigning a proposal to a different client from edit view.
 */
import { test, expect } from '../helpers/test.js';
import { mockApi } from '../helpers/api.js';
import { setAuthLocalStorage } from '../helpers/auth.js';
import { ADMIN_PROPOSAL_UPDATE_CLIENT } from '../helpers/flow-tags.js';
import { selectProposalDestination } from '../helpers/proposal-navigation.js';

const PROPOSAL_ID = 44;

const initialProposal = {
  id: PROPOSAL_ID,
  uuid: '44444444-1111-1111-1111-444444444444',
  title: 'Migracion CRM',
  client_name: 'Cliente Actual',
  client_email: 'actual@example.com',
  client_phone: '+57 300 000 0001',
  status: 'draft',
  language: 'es',
  total_investment: '4500000',
  currency: 'COP',
  view_count: 0,
  heat_score: 5,
  sent_at: null,
  is_active: true,
  created_at: '2026-04-01T12:00:00Z',
  sections: [],
  requirement_groups: [],
  client: {
    id: 701,
    name: 'Cliente Actual',
    email: 'actual@example.com',
    phone: '+57 300 000 0001',
    company: 'ActualCo',
    is_email_placeholder: false,
  },
};

const reassignedClient = {
  id: 702,
  name: 'Cliente Nuevo',
  email: 'nuevo@example.com',
  phone: '+57 311 222 3344',
  company: 'NuevoCo',
  is_email_placeholder: false,
  total_proposals: 1,
};

test.describe.configure({ timeout: 60_000 });

test.describe('Admin Proposal Update Client', () => {
  test.beforeEach(async ({ page }) => {
    await setAuthLocalStorage(page, {
      token: 'e2e-admin-token',
      userAuth: { id: 8100, role: 'admin', is_staff: true },
    });
  });

  // Falla si una propuesta que ya se abrió cambia de cliente y nadie avisa que su enlace nombra al anterior.
  test('says that a link somebody has still names the previous client', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const opened = { ...initialProposal, slug: 'cliente-actual', view_count: 3 };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(opened);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([reassignedClient]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        return json({ ...opened, client_name: reassignedClient.name, client: reassignedClient });
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('nuevo');
    await page.getByTestId('client-autocomplete-option-702').click();
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByText('El enlace sigue a nombre de «Cliente Actual».')).toBeVisible();
  });

  // Falla si el teléfono y la empresa del cliente anterior se guardan en la ficha del que se acaba de elegir.
  test('leaves blank the contact data that the new client lacks', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const bareClient = { ...reassignedClient, phone: '', company: '' };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    let saved = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(initialProposal);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([bareClient]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        saved = route.request().postDataJSON();
        return json({ ...initialProposal, client_name: bareClient.name, client_phone: '', client: bareClient });
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('nuevo');
    await page.getByTestId('client-autocomplete-option-702').click();

    await expect(page.getByTestId('edit-client-name')).toHaveValue('Cliente Nuevo');
    await expect(page.getByTestId('edit-client-phone')).toHaveValue('');
    await expect(page.getByTestId('edit-client-company')).toHaveValue('');

    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByRole('alert')).toContainText('Cambios guardados.');
    expect(saved).toEqual({ client_id: 702, create_new_client: false, propagate_client_updates: true });
  });

  // Falla si corregir un dato del cliente lleva a su ficha lo que estaba escrito sólo para esta propuesta.
  test('saves only the contact data that was corrected', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    let current = { ...initialProposal, client_email: 'solo-esta-propuesta@example.com' };
    const saves = [];
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(current);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        saves.push(route.request().postDataJSON());
        current = { ...current, ...saves.at(-1) };
        return json(current);
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('edit-client-phone').fill('+57 311 000 0002');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByRole('alert')).toContainText('Cambios guardados.');
    expect(saves).toEqual([
      { client_phone: '+57 311 000 0002', create_new_client: false, propagate_client_updates: true },
    ]);
    await expect(page.getByTestId('edit-client-email')).toHaveValue('solo-esta-propuesta@example.com');

    await page.getByTestId('edit-client-email').fill('correo-nuevo@example.com');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();
    await expect.poll(() => saves.length).toBe(2);
    expect(saves[1]).toEqual({
      client_email: 'correo-nuevo@example.com', create_new_client: false, propagate_client_updates: true,
    });
  });

  // Falla si lo que se corrige del cliente recién elegido no llega a su ficha, o llega junto con lo que no se tocó.
  test('saves what was corrected of the client that was just picked', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const corrected = { ...reassignedClient, phone: '+57 311 000 0002' };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    let saved = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(initialProposal);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([reassignedClient]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        saved = route.request().postDataJSON();
        return json({
          ...initialProposal, client_name: corrected.name, client_email: corrected.email, client_phone: corrected.phone, client: corrected,
        });
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('nuevo');
    await page.getByTestId('client-autocomplete-option-702').click();
    await page.getByTestId('edit-client-phone').fill('+57 311 000 0002');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByRole('alert')).toContainText('Cambios guardados.');
    expect(saved).toEqual({
      client_id: 702, client_phone: '+57 311 000 0002', create_new_client: false, propagate_client_updates: true,
    });
    await expect(page.getByTestId('edit-client-email')).toHaveValue('nuevo@example.com');
  });

  // Falla si la dirección a la que sigue escribiendo la propuesta queda escondida porque la ficha ya no tiene correo, o si vuelve a la ficha sin que nadie la toque.
  test('shows the address that the proposal still uses when its client has none', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    let current = {
      ...initialProposal,
      client: { ...initialProposal.client, email: 'cliente_701@temp.example.com', is_email_placeholder: true },
    };
    const saves = [];
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(current);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        saves.push(route.request().postDataJSON());
        current = { ...current, ...saves.at(-1) };
        return json(current);
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    const email = page.getByTestId('edit-client-email');
    const save = page.getByRole('button', { name: 'Guardar cliente' });
    await expect(email).toHaveValue('actual@example.com');
    await expect(page.getByText('los correos de esta propuesta van a actual@example.com.')).toBeVisible();

    await page.getByTestId('edit-client-phone').fill('+57 311 000 0002');
    await save.click();
    await expect.poll(() => saves.length).toBe(1);
    expect(saves[0]).toEqual({ client_phone: '+57 311 000 0002', create_new_client: false, propagate_client_updates: true });

    await email.fill('');
    await save.click();
    await expect(page.getByText('las automatizaciones de correo están pausadas')).toBeVisible();
    expect(saves[1]).toEqual({ client_email: '', create_new_client: false, propagate_client_updates: true });
    await expect(email).toHaveValue('');
  });

  // Falla si, al quitar al cliente, lo que se escribe se guarda en su ficha; o si volver a él trae datos distintos de los guardados.
  test('asks for a client before saving and restores what was saved for the linked one', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    const proposal = { ...initialProposal, client_email: 'solo-esta-propuesta@example.com' };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    let saves = 0;
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(proposal);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([initialProposal.client]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        saves += 1;
        return json(proposal);
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    const picker = page.getByTestId('proposal-edit-client-autocomplete');
    const email = page.getByTestId('edit-client-email');
    await expect(email).toHaveValue('solo-esta-propuesta@example.com');

    await page.getByRole('button', { name: /^(Limpiar selección de cliente|Clear client selection)$/ }).click();
    await picker.press('Escape');
    await expect(picker).toHaveValue('');
    await expect(email).toHaveValue('');

    await email.fill('otra-persona@example.com');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();
    await expect(page.getByRole('alert').filter({ hasText: 'Elige un cliente antes de guardar.' })).toBeVisible();
    expect(saves).toBe(0);

    await picker.fill('actual');
    await page.getByTestId('client-autocomplete-option-701').click();
    await expect(email).toHaveValue('solo-esta-propuesta@example.com');
  });

  // Falla si el correo de otro cliente se rechaza sin decir, junto al campo, de quién es; o si el aviso sigue ahí al corregirlo.
  test('says under the email whose it is when a new client cannot have it', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:error'],
  }, async ({ page }) => {
    const reason = 'Ese correo ya es de «Ana Ruiz». Búscalo en la lista de clientes para usarlo.';
    const json = (body, status = 200) => ({ status, contentType: 'application/json', body: JSON.stringify(body) });
    let sent = null;
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(initialProposal);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        sent = route.request().postDataJSON();
        return json({ client_email: [reason] }, 400);
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('Beto Gil');
    await page.getByTestId('client-autocomplete-create-new').click();
    await page.getByTestId('edit-client-email').fill('ana@example.com');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByTestId('edit-client-email-error')).toHaveText(reason);
    expect(sent).toMatchObject({ client_id: null, client_name: 'Beto Gil', create_new_client: true });
    await expect(page.getByTestId('edit-client-name')).toHaveValue('Beto Gil');

    await page.getByTestId('edit-client-email').fill('beto@example.com');
    await expect(page.getByTestId('edit-client-email-error')).toHaveCount(0);
  });

  // Falla si, después de guardar, los campos siguen diciendo lo escrito: el guardado siguiente lo pondría en la ficha de ese cliente.
  test('shows the client that the server kept, and saves that one the next time', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const kept = {
      id: 703, name: 'Beto Gil Ríos', email: 'beto@example.com', phone: '', company: 'Gil y Cía', is_email_placeholder: false,
    };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    const saves = [];
    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(initialProposal);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        saves.push(route.request().postDataJSON());
        return json({
          ...initialProposal, client_name: kept.name, client_email: kept.email, client_phone: kept.phone, client: kept,
        });
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('Beto');
    await page.getByTestId('client-autocomplete-create-new').click();
    await page.getByTestId('edit-client-email').fill('BETO@example.com');
    await page.getByTestId('edit-client-phone').fill('+57 300 999 8877');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByTestId('edit-client-name')).toHaveValue('Beto Gil Ríos');
    await expect(page.getByTestId('edit-client-email')).toHaveValue('beto@example.com');
    await expect(page.getByTestId('edit-client-phone')).toHaveValue('');
    await expect(page.getByTestId('edit-client-company')).toHaveValue('Gil y Cía');

    await page.getByTestId('edit-client-company').fill('Gil Hermanos');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();
    await expect.poll(() => saves.length).toBe(2);
    expect(saves[1]).toEqual({ client_company: 'Gil Hermanos', create_new_client: false, propagate_client_updates: true });
  });

  test('reassigns the proposal to a different client and syncs snapshot fields', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    let capturedPayload = null;

    await mockApi(page, async ({ route, apiPath, method }) => {
      if (apiPath === 'auth/check/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify({ user: { username: 'admin', is_staff: true } }) };
      }

      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify(initialProposal) };
      }

      if (apiPath === 'proposals/') {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([initialProposal]) };
      }

      if (apiPath.startsWith('proposals/client-profiles/search/')) {
        return { status: 200, contentType: 'application/json', body: JSON.stringify([reassignedClient]) };
      }

      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        capturedPayload = route.request().postDataJSON();
        return {
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            ...initialProposal,
            client_name: reassignedClient.name,
            client_email: reassignedClient.email,
            client_phone: reassignedClient.phone,
            client: reassignedClient,
          }),
        };
      }

      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await expect(page.getByTestId('proposal-edit-client-autocomplete')).toBeVisible({ timeout: 20_000 });

    const autocomplete = page.getByTestId('proposal-edit-client-autocomplete');
    await autocomplete.fill('nuevo');
    await expect(page.getByTestId('client-autocomplete-option-702')).toBeVisible({ timeout: 5_000 });
    await page.getByTestId('client-autocomplete-option-702').click();

    await expect(page.getByTestId('edit-client-name')).toHaveValue('Cliente Nuevo');
    await expect(page.getByTestId('edit-client-email')).toHaveValue('nuevo@example.com');
    await expect(page.getByTestId('edit-client-phone')).toHaveValue('+57 311 222 3344');
    await expect(page.getByTestId('edit-client-company')).toHaveValue('NuevoCo');

    const [response] = await Promise.all([
      page.waitForResponse((res) => res.url().includes(`/api/proposals/${PROPOSAL_ID}/update/`) && res.request().method() === 'PATCH'),
      page.getByRole('button', { name: 'Guardar cliente' }).click(),
    ]);
    await response.finished();

    expect(capturedPayload).toEqual({ client_id: 702, create_new_client: false, propagate_client_updates: true });

    await expect(page.getByRole('alert')).toContainText('Cambios guardados.');
  });

  // Falla si, al pasar la propuesta a otro cliente, nadie avisa que el saludo escrito a mano es de otro.
  test('says that a greeting written by hand still names someone else', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const greeted = {
      ...initialProposal,
      sections: [{
        id: 9, section_type: 'greeting', title: 'Saludo', order: 0, is_enabled: true,
        content_json: { clientName: 'Equipo de Cliente Actual' },
      }],
    };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(greeted);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([reassignedClient]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        return json({ ...greeted, client_name: reassignedClient.name, client: reassignedClient });
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('nuevo');
    await page.getByTestId('client-autocomplete-option-702').click();
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByText('El saludo sigue a nombre de «Equipo de Cliente Actual».')).toBeVisible();
  });

  // Falla si se corrige el nombre del cliente y nadie avisa que la página y el PDF siguen saludando al anterior.
  test('says that the greeting keeps the name before it was corrected', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const greeted = {
      ...initialProposal,
      sections: [{
        id: 9, section_type: 'greeting', title: 'Saludo', order: 0, is_enabled: true,
        content_json: { clientName: 'Cliente Actual' },
      }],
    };
    const corrected = { client_name: 'Clienta Actual', client: { ...initialProposal.client, name: 'Clienta Actual' } };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(greeted);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') return json({ ...greeted, ...corrected });
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('edit-client-name').fill('Clienta Actual');
    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByText('El saludo sigue a nombre de «Cliente Actual».')).toBeVisible();
  });

  // Falla si «Guardar cliente» le saca al contrato los datos de quien firma sin decirlo antes.
  test('says before saving that the contract data will be asked again', {
    tag: [...ADMIN_PROPOSAL_UPDATE_CLIENT, '@role:admin', '@outcome:success'],
  }, async ({ page }) => {
    const signed = { ...initialProposal, contract_signer_on_client_change: 'ask_again' };
    const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
    await mockApi(page, async ({ apiPath, method }) => {
      if (apiPath === 'auth/check/') return json({ user: { username: 'admin', is_staff: true } });
      if (apiPath === `proposals/${PROPOSAL_ID}/detail/`) return json(signed);
      if (apiPath.startsWith('proposals/client-profiles/search/')) return json([reassignedClient]);
      if (apiPath === `proposals/${PROPOSAL_ID}/update/` && method === 'PATCH') {
        return json({
          ...signed, client_name: reassignedClient.name, client: reassignedClient, contract_signer_on_client_change: '',
        });
      }
      return null;
    });

    await page.goto(`/panel/proposals/${PROPOSAL_ID}/edit`, { waitUntil: 'domcontentloaded' });
    await selectProposalDestination(page, 'project', 'project-data');
    await page.getByTestId('proposal-edit-client-autocomplete').fill('nuevo');
    await page.getByTestId('client-autocomplete-option-702').click();
    const notice = page.getByTestId('proposal-contract-signer-notice');
    await expect(notice).toContainText('Se van a pedir de nuevo los datos del contrato');

    await page.getByRole('button', { name: 'Guardar cliente' }).click();

    await expect(page.getByRole('alert').filter({ hasText: 'Cambios guardados.' })).toBeVisible();
    await expect(notice).toBeHidden();
  });
});
