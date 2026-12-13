### FLOW: `diagnostic-public-view`

- **Module:** diagnostic
- **Role:** guest (via a shared diagnostic link)
- **Priority:** P1
- **Routes:** `/diagnostic/:reference` (UUID or slug)
- **Description:** Client opens the public diagnostic link (no Nuxt global header — `layout: false`) and navigates the 8 JSON-driven section components (Purpose / Radiography / Categories / DeliveryStructure / ExecutiveSummary / Cost / Timeline / Scope). Navigation is via a floating sidebar index (`DiagnosticIndex.vue`) — hamburger toggle top-left, panel slides in with numbered badges and visited checkmarks. Server-side filtering returns only sections whose `visibility ∈ {phase, both}` where `phase = 'final' if final_sent_at else 'initial'`. Per-section dwell time is recorded via `DiagnosticViewEvent` + `DiagnosticSectionView`.
- **Steps:**
  1. Client opens the diagnostic link by UUID or slug.
  2. The viewer loads `GET /api/diagnostics/public/:uuid/` or `GET /api/diagnostics/public/by-slug/:slug/`. The successful response supplies the canonical UUID.
  3. After a successful read, the viewer sends its `session_id` to `POST /api/diagnostics/public/:uuid/track/`. The POST records the visit and increments `view_count`. Panel preview skips public telemetry.
  4. [Branch: SENT + no `final_sent_at`] — Only `initial`/`both` sections are returned by the API and appear in the sidebar index.
  5. [Branch: SENT + `final_sent_at`] — Sections with `final` visibility (e.g. `executive_summary`) also appear; footer shows accept/reject buttons.
  6. The viewer sends elapsed time to `POST /api/diagnostics/public/:uuid/track-section/` when the client changes sections. The final section uses the same UUID and session on a route change or `pagehide`, with `navigator.sendBeacon` when available.
  7. Client clicks "Aceptar propuesta" → POST `/api/diagnostics/public/:uuid/respond/` with `decision: 'accept'`.
  8. Status transitions to `accepted`; acceptance footer replaces the CTA.
- **Coverage:** ✅ Covered
- **E2E Spec:** `e2e/public/diagnostic-public-view.spec.js` + `e2e/admin/admin-diagnostic-sections.spec.js` (initial-phase visibility filter)
