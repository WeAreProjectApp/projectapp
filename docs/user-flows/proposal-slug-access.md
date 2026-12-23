### FLOW: `proposal-slug-access`

- **Module:** proposal
- **Role:** guest
- **Priority:** P1
- **Routes:** `/proposal/:slug`
- **Description:** The public proposal is reachable via a human-readable slug URL (in addition to its UUID), resolving to the same proposal view. A proposal that was never sent nor opened by a client, even if it already expired, opens by slug only for staff; to anyone else it answers as a missing proposal, and its shareable link carries the UUID.
- **Coverage:** ✅ Covered
- **E2E Spec:** `e2e/proposal/proposal-slug-access.spec.js`
