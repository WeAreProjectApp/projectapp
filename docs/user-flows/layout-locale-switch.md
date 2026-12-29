### FLOW: `layout-locale-switch`

- **Module:** layout
- **Role:** guest/admin
- **Priority:** P2
- **Routes:** All pages with locale prefix (`/en-us/`, `/es-co/`)
- **Description:** Remember a visitor's explicit choice of English or Spanish. Visiting a localized page creates no preference.
- **Steps:**
  1. The visitor opens a localized page. The site clears any language saved by an older version from a page visit.
  2. The visitor clicks the language button in the navbar.
  3. The site remembers the choice before opening the same page in the other language.
  4. Following a link in another language leaves the choice unchanged.
  5. The next visit to `/` opens the home page in the chosen language.
- **Coverage:** ✅ Covered
- **E2E Spec:** `e2e/layout/layout-locale.spec.js`
