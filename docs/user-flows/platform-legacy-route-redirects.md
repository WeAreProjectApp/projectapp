### FLOW: `platform-legacy-route-redirects`

- **Module:** platform
- **Role:** platform-admin / platform-client
- **Priority:** P2
- **Routes:** `/platform`, `/platform/dashboard`, `/platform/board`, `/platform/bugs`, `/platform/changes`, `/platform/deliverables`, `/platform/payments`, `/platform/access`, `/platform/collection-accounts`, `/platform/collection-accounts/:id`, `/platform/projects/:id/board`, `/platform/projects/:id/requirements`
- **Description:** Authenticated users opening a compatibility alias for a retired platform surface land on `/platform/projects`, or on the deliveries of their project, without returning to the legacy route or entering a redirect loop. A link to a requirement of the former discovery page opens that same requirement in the deliveries.
- **Outcome:** `success`
- **Coverage:** ✅ Covered in the five canonical responsive profiles.
- **E2E Spec:** `e2e/responsive/catalog-matrix.spec.js` and, for the link to a requirement, `e2e/delivery/delivery-cases.spec.js`
