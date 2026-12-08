# AGENTS.md — Sol 3556 Site Architecture & Editorial Guardrails

## 1. Epistemic Separation (Non-Negotiable)
- **Measurement pages (`/`, `/findings/`, `/explorer/`, `/limitations/`, `/method/`, `/data/`)** report **only** verified quantitative results, limitations, and provenance from `curiosity-sol-3556-metrology` (v1.0.1, DOI `10.5281/zenodo.24950324`). Never introduce origin speculation or unverified claims on these pages.
- **Perspective page (`/perspective/`)** is the sole home of the author's opinion essay. It must remain outside the primary header navigation (linked from the footer and the end of `/findings/`) and retain its explicit top banner separating author opinion from the technical measurement record.

## 2. Single Source of Truth for Numbers
- **Never hand-type numerical measurements into HTML templates.** Every metric on the site must come from `public/data/facts.json` via `data-fact="..."` placeholders populated by `scripts/build.py` and verified by `scripts/check_facts.py`.
- `scripts/sync_from_archive.py` verifies `ARCHIVE_MANIFEST.sha256` in `curiosity-sol-3556-metrology` before exporting data, images, or downloads.

## 3. Design & Engineering Standards
- **Editorial minimalism:** High-contrast typography-first layout (system serif headlines, clean sans body, monospace metadata), generous whitespace, no glowing gradients, no glassmorphism, no third-party trackers or external font requests.
- **Accessibility & Performance:** Semantic HTML, full keyboard navigation, `prefers-reduced-motion`, OS text scaling (`rem`), light + dark `color-scheme` with `light-dark()`, strict CSP in `netlify.toml`, and Lighthouse targets (Performance ≥ 95, Accessibility = 100, Best Practices = 100, SEO ≥ 95).
