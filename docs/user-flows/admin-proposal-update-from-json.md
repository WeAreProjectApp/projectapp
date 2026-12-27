### FLOW: `admin-proposal-update-from-json`

- **Module:** admin
- **Role:** admin
- **Priority:** P2
- **Routes:** `/panel/proposals/:id/edit` (JSON re-import panel)
- **Description:** Re-import a complete JSON payload over an existing proposal — distinct from `admin-proposal-create-from-json` which creates a new proposal. The admin pastes/uploads JSON in the edit screen; the store calls `PUT /api/proposals/:id/update-from-json/` which replaces metadata and each known section's `content_json`. Unrecognized section keys come back as a `warnings` array; sections not present in the payload are left unchanged.
- **Steps:**
  1. Admin opens `/panel/proposals/:id/edit` and switches to the JSON re-import panel.
  2. Admin pastes (or uploads) a JSON payload that follows the `create-from-json` template shape.
  3. Admin clicks "Actualizar desde JSON".
  4. Frontend store calls `proposalStore.updateProposalFromJSON(id, payload)` → `PUT /api/proposals/:id/update-from-json/`.
  5. Backend validates via `ProposalFromJSONSerializer` (with the bound proposal in context, so an unchanged past `expires_at` is allowed), updates metadata fields, replaces section `content_json` for matching keys, and logs each changed field.
  6. Success toast "Propuesta actualizada desde JSON."; if the JSON contained unmapped section keys, the response includes a `warnings` array which the UI surfaces.
- **Branches:**
  - [Branch A — happy path] Valid JSON → 200 with refreshed proposal payload.
  - [Branch B — unknown section keys] Payload includes unrecognized keys → 200 + `warnings` listing them.
  - [Branch C — invalid `expires_at`] New value in the past → 400 from `validate_expires_at` (unless the value matches the proposal's stored `expires_at`).
  - [Branch D — same client] The payload repeats the proposal's address, or leaves it out → the proposal keeps its client and the contact written on it; if the payload names someone else, a warning says who keeps it.
  - [Branch E — another client on a proposal with a project] The payload brings another client id or another address → 400 with the reason, and nothing is saved.
  - [Branch F — another client on a proposal without a project] The proposal moves to the client of that address, or to a new one; the phone it had is not copied to that client's record.
  - [Branch G — cases that leave or that the client reads] The `requirementsDiscovery` block drops cases or test data, or changes a case that was already published → 409 `cases_confirmation_required`. A second modal shows the sentence of the server, which names them and the delivery they reach, and accepting it sends the same payload with `confirm` and `preview_hash`. A case that the client approved is refused with its code, and nothing is saved.
- **Coverage:** ✅ Covered (happy path, the confirmation of cases that leave, unknown keys riding the PUT with a 200+warnings response, and the keep-expires_at-on-expired branch; asserted 2026-07-23). The JSON tab shows the API's `warnings` and the reason of a refusal as the server wrote them.
- **E2E Spec:** `e2e/admin/admin-proposal-update-from-json.spec.js`
