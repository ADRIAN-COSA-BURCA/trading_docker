# Accessibility Audit Summary (Static + WCAG 2.2 AA Remediation)

## WAVE Issues Fixed in Code
- **Missing Form Labels (Severe):** Replaced `dcc.Dropdown(id="period-dropdown")` and `dcc.Dropdown(id="dropdown-fav-lists")` with native `dbc.Select` so `<label for="...">` binds directly to a native `<select id="...">` control.
- **Heading Hierarchy / Empty Headings:** Converted skipped `H6` card headers and nested `H2`-inside-`H6` KPI values to properly ordered `H2` (styled `.h6`) and `html.Div` elements; added non-empty default title in `financial-modal-title`.
- **Contrast (WCAG 1.4.3):** Raised low-contrast greys (`#888`, `#666`, `#AAAAAA` on dark surfaces `#1e2126`–`#252a32`) to `#c9d1d9` / `#d1d5db` (contrast ratio > 9:1). Fixed Intrinsic Value scenario cards, news card metadata, and `analyze-button` contrast in previous pass.
- **Keyboard Navigation (WCAG 2.1.1):** Added `assets/a11y.js` so `Enter`/`Space` activates `[role="button"][tabindex="0"]` financial cards.
- **Accessible Buttons (DBC 2.0.4 compatible):** All 24 icon-only `dbc.Button` controls use Bootstrap `.visually-hidden` text labels + `aria-hidden="true"` on decorative emojis + `title` tooltips.
- **Document & Landmarks:** `<html lang="en">`, `.skip-link`, `<header>`, `<nav aria-label="...">`, `<main id="main-content">`, `aria-live="polite"` on dynamic content regions.

## Live WAVE Screenshot Findings (2026-12-22 — Before -> Fixed)
Screenshot on `http://localhost:8080` reported **9 Errors**, **8 Contrast Errors**, and **2 Alerts**:
- **9 Errors (`9 Broken ARIA reference`):** `dbc.Tabs` generates `aria-controls="react-aria-...-tabpane-null"` pointing to non-existent pane IDs when tab content is rendered externally into `#tab-content`, plus empty `.tab-pane[role="tabpanel"]` elements. Fixed in `assets/a11y.js` via `fixBrokenAria()` (runs on load + `MutationObserver`): redirects dangling `[role="tab"][aria-controls]` to `#tab-content` (or removes if absent), removes `role`/`aria-labelledby` and marks `aria-hidden="true"` on empty `.tab-pane[role="tabpanel"]` placeholders, and strips dangling IDs from `aria-labelledby`/`aria-describedby`.
- **8 Contrast Errors (`8 Very low contrast`):** The 8 inactive `.nav-tabs .nav-link` buttons inherited Bootstrap light-mode dark text on the dark background. Fixed in `assets/styles.css` with high-contrast dark-theme `.nav-tabs .nav-link` rules (`#e6edf3` on `#161b22`, hover `#ffffff` on `#21262d`, active `#0d1117` on `#88ebbd`).
- **2 Alerts (`2 Skipped heading level`):** Green KPI stat cards (`ui_components.py` `make_card`) jumped `H1` → `H5`, and modal/tab section headings skipped to `H4`/`H5`/`H6`. Converted `make_card` title to `html.Div` and normalised skipped headings to proper `H2`/`H3` hierarchy with Bootstrap display classes (`.h4`, `.h5`, `.h6`) across `ui_components.py`, `ui_layouts.py`, and `tab_layouts.py`.

## Live WAVE Before / After Results (`http://localhost:8080`, 2026-12-22)

| Metric | Before (`44afebb` pre-fix) | After (`44afebb` live re-run) |
|---|---|---|
| Errors | 9 (9 Broken ARIA reference) | **0** |
| Contrast Errors | 8 (8 Very low contrast) | **0** |
| Alerts | 2 (2 Skipped heading level) | **1** |
| Features | — | **5** |
| Structural Elements | — | **12** |
| ARIA | — | **40** |
| AIM Score | — | **10 / 10** |

## Verification Status
- Automated tab-rendering serialization verified (all 7 tabs + modals/tables render cleanly without errors).
- **Live WAVE verified (2026-12-22):** **0 Errors**, **0 Contrast Errors**, **1 Alert**, **AIM Score: 10/10** on `http://localhost:8080` (WAVE message: *"Congratulations! No errors were detected!"*).
- **Remaining optional checks:** Run Lighthouse Accessibility and the W3C CSS Validator on `http://localhost:8080` / `assets/styles.css` for additional dissertation metrics, and manually verify the 1 remaining WAVE alert and keyboard/screen-reader flows across all tabs.
