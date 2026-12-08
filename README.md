# Curiosity Sol 3556 — Research Publication & Explorer Site

Static Netlify website for the Curiosity Mastcam-100 Sol 3556 quantitative image metrology and 3D physics-based forward-modeling archive (`v1.0.1`, DOI [10.5281/zenodo.24950324](https://doi.org/10.5281/zenodo.24950324)).

## Architecture

- **Zero runtime frameworks or third-party assets:** Plain HTML, modern CSS (`color-scheme`, `light-dark()`, `@container`, native Popover navigation), and progressive-enhancement vanilla JS.
- **Archive-verified single source of truth:** `scripts/sync_from_archive.py` verifies `ARCHIVE_MANIFEST.sha256` in `d:\projects\curiosity-sol-3556-metrology`, generates `public/data/facts.json` and `public/data/stations.json`, renders display crops directly from the calibrated DRXX arrays (`calibrated_crops.npz`), rasterizes the vector paper figures, and copies verified download bundles into `public/downloads/`.
- **Build-time fact injection & verification:** `scripts/build.py` renders `src/pages/*.html` into `public/` with `data-fact` values baked directly into static HTML (fully readable with JavaScript disabled), content-hashes CSS/JS assets, and computes the exact SHA-256 CSP hash for the inline FOUC-prevention snippet.

## Local Workflow

```powershell
# 1. Sync & verify against the frozen metrology archive
python scripts/sync_from_archive.py

# 2. Build static site into public/
python scripts/build.py

# 3. Verify all rendered numbers against facts.json and audit links/alts
python scripts/check_facts.py
python scripts/check_links.py --skip-http

# 4. Preview locally
python -m http.server 8080 --directory public
```

## Provenance & Licenses

- **Imagery:** NASA/JPL-Caltech/MSSS PDS calibrated Mastcam RDR products (`3556MR1025170721700585C00_DRXX`, `3556ML1025170721006376C00_DRXX`, `3556ML1025170731006377C00_DRXX`).
- **Research, documentation & figures:** Justin Bogner / CambrianMinds — CC BY 4.0.
- **Code:** MIT.
