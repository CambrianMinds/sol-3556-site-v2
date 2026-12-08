"""Static site builder for Curiosity Sol 3556.

Reads `public/data/facts.json` + `public/data/stations.json` and `src/` templates/assets,
content-hashes CSS/JS into `public/assets/`, populates all `data-fact` values and
responsive data tables at build time (no JS required to read the site), updates the exact
CSP SHA-256 hash for the inline FOUC-prevention script in `netlify.toml`, and emits
`robots.txt` and `sitemap.xml`.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = SITE_ROOT / "src"
PUBLIC_DIR = SITE_ROOT / "public"
ASSETS_SRC = SRC_DIR / "assets"
ASSETS_OUT = PUBLIC_DIR / "assets"
NETLIFY_TOML = SITE_ROOT / "netlify.toml"

FOUC_SCRIPT = (
    "try{document.querySelector('meta[name=\"color-scheme\"]').content="
    "localStorage.getItem('color-scheme')??'light dark';}catch(e){}"
)

PAGES = [
    {
        "src": "index.html",
        "out": "index.html",
        "route": "/",
        "nav": "/",
        "title": "Curiosity Sol 3556 — Quantitative Image Metrology & 3D Forward Modeling",
        "description": "Sub-pixel geometric metrology and physics-based 3D CAHVOR forward modeling of a centimetre-scale object photographed by NASA's Curiosity rover on Sol 3556.",
        "extra_head": "",
        "extra_scripts": "",
    },
    {
        "src": "findings.html",
        "out": "findings/index.html",
        "route": "/findings/",
        "nav": "/findings/",
        "title": "Findings — Curiosity Sol 3556 Metrology",
        "description": "Complete sub-pixel boundary measurements, competing-shape falsification, out-of-sample predictions, 3D radiance modeling, RGB spectroscopy, and stereo checks.",
        "extra_head": "",
        "extra_scripts": "",
    },
    {
        "src": "explorer.html",
        "out": "explorer/index.html",
        "route": "/explorer/",
        "nav": "/explorer/",
        "title": "Interactive Explorer — Curiosity Sol 3556",
        "description": "Inspect the 111 measured boundary stations, the 6-parameter cylindrical fit, and the withheld far-arc prediction directly over calibrated Mastcam-100 pixels.",
        "extra_head": '<link rel="stylesheet" href="{{ASSET:explorer.css}}">',
        "extra_scripts": '<script src="{{ASSET:explorer.js}}" defer></script>',
    },
    {
        "src": "limitations.html",
        "out": "limitations/index.html",
        "route": "/limitations/",
        "nav": "/limitations/",
        "title": "Limitations & Epistemic Scope — Curiosity Sol 3556",
        "description": "Explicit physical, optical, and statistical bounds of the Curiosity Sol 3556 dataset: far-arc chord length, PSF smoothing, cylinder-versus-frustum trade-off, and selection effects.",
        "extra_head": "",
        "extra_scripts": "",
    },
    {
        "src": "method.html",
        "out": "method/index.html",
        "route": "/method/",
        "nav": "/method/",
        "title": "Method & Reproduction — Curiosity Sol 3556",
        "description": "Reproducible verification pipeline, frozen archive lineage (commit ca6e3c2457db), and the exact commands to verify every metric and rebuild both PDFs.",
        "extra_head": "",
        "extra_scripts": "",
    },
    {
        "src": "data.html",
        "out": "data/index.html",
        "route": "/data/",
        "nav": "/data/",
        "title": "Data, Downloads & Citation — Curiosity Sol 3556",
        "description": "Download both technical PDFs, frozen CSV/JSON datasets, SHA-256 checksums, the v1.0.1 release archive, and BibTeX/CFF citation metadata.",
        "extra_head": "",
        "extra_scripts": "",
    },
    {
        "src": "perspective.html",
        "out": "perspective/index.html",
        "route": "/perspective/",
        "nav": "",
        "title": "Perspective: Six Numbers on Mars — Justin Bogner",
        "description": "Author's plain-language opinion essay interpreting the verified Curiosity Sol 3556 measurements, kept explicitly separate from the technical reports.",
        "extra_head": "",
        "extra_scripts": "",
    },
    {
        "src": "404.html",
        "out": "404.html",
        "route": "/404.html",
        "nav": "",
        "title": "Page Not Found — Curiosity Sol 3556",
        "description": "The requested page could not be found in the Curiosity Sol 3556 metrology archive.",
        "extra_head": "",
        "extra_scripts": "",
    },
]


def content_hash_assets() -> dict[str, str]:
    """Copy CSS/JS from src/assets/ to public/assets/ with 8-char content hashes."""
    ASSETS_OUT.mkdir(parents=True, exist_ok=True)
    for old in ASSETS_OUT.iterdir():
        if old.is_file():
            old.unlink()

    mapping: dict[str, str] = {}
    for p in sorted(ASSETS_SRC.iterdir()):
        if not p.is_file():
            continue
        raw = p.read_bytes()
        h8 = hashlib.sha256(raw).hexdigest()[:8]
        out_name = f"{p.stem}.{h8}{p.suffix}"
        (ASSETS_OUT / out_name).write_bytes(raw)
        mapping[p.name] = f"/assets/{out_name}"
    return mapping


def render_table(
    table_id: str,
    caption: str,
    headers: list[str],
    rows: list[list[str]],
    numeric_cols: set[int] | None = None,
    highlight_row: int | None = None,
) -> str:
    """Render an accessible responsive table per modern-web-guidance `responsive-table`."""
    numeric_cols = numeric_cols or set()
    th_cells = "".join(
        f'<th scope="col"{(" class=\"num\"" if i in numeric_cols else "")}>{html.escape(h)}</th>'
        for i, h in enumerate(headers)
    )
    body_rows = []
    for r_idx, row in enumerate(rows):
        cls = ' class="row-highlight"' if r_idx == highlight_row else ""
        cells = []
        for c_idx, val in enumerate(row):
            num_cls = ' class="num"' if c_idx in numeric_cols else ""
            if c_idx == 0:
                cells.append(f'<th scope="row">{val}</th>')
            else:
                lbl = html.escape(headers[c_idx], quote=True)
                cells.append(f'<td data-label="{lbl}"{num_cls}>{val}</td>')
        body_rows.append(f"<tr{cls}>" + "".join(cells) + "</tr>")

    return (
        f'<div tabindex="0" role="region" aria-labelledby="{table_id}-caption" class="table-wrapper">\n'
        f"  <table>\n"
        f'    <caption id="{table_id}-caption">{html.escape(caption)}</caption>\n'
        f"    <thead><tr>{th_cells}</tr></thead>\n"
        f"    <tbody>\n      " + "\n      ".join(body_rows) + "\n    </tbody>\n"
        f"  </table>\n"
        f"</div>"
    )


def build_tables(facts_data: dict, stations_data: dict) -> dict[str, str]:
    t = facts_data["tables"]
    f = facts_data["facts"]

    conic_html = render_table(
        "tbl-conic",
        "Competing-shape fits to the 35 sunlit near-arc stations (A)",
        ["Model", "k", "RMS (px)", "Max (px)", "χ²_red", "ΔAIC"],
        [
            [html.escape(r["label"]), str(r["k"]), r["rms_px"], r["max_px"], r["chi2_red"], r["daic"]]
            for r in t["conic"]
        ],
        numeric_cols={1, 2, 3, 4, 5},
        highlight_row=0,
    )

    pred_html = render_table(
        "tbl-pred",
        "Pre-specified out-of-sample predictive validation protocols",
        ["Prediction test", "Scored points", "RMS (px)", "RMS (mm)"],
        [
            [
                "Far arc, six positioning anchors",
                "18",
                f'<span data-fact="six_anchor_rms_px">{f["six_anchor_rms_px"]}</span>',
                f'<span data-fact="six_anchor_rms_mm">{f["six_anchor_rms_mm"]}</span>',
            ],
            [
                "Far arc, 5-fold guarded blocks",
                "24",
                f'<span data-fact="guarded_rear_rms_px">{f["guarded_rear_rms_px"]}</span>',
                f'<span data-fact="guarded_rear_rms_mm">{f["guarded_rear_rms_mm"]}</span>',
            ],
            [
                "All three boundaries, 5-fold guarded blocks",
                "85",
                f'<span data-fact="guarded_joint_rms_px">{f["guarded_joint_rms_px"]}</span>',
                f'<span data-fact="guarded_joint_rms_mm">{f["guarded_joint_rms_mm"]}</span>',
            ],
            [
                "Entire upper boundary withheld",
                "26",
                f'<span data-fact="dorsal_withheld_rms_px">{f["dorsal_withheld_rms_px"]}</span>',
                f'<span data-fact="dorsal_withheld_rms_mm">{f["dorsal_withheld_rms_mm"]}</span>',
            ],
        ],
        numeric_cols={1, 2, 3},
        highlight_row=0,
    )

    fm_html = render_table(
        "tbl-fm",
        f"10-model 3D forward radiance fits across {f['fm_n_px']} valid all-band DRXX pixels",
        ["Forward model", "k", "RMS", "χ²_red", "ΔAIC", "ΔAIC_eff", "Geometry (R_near → R_far, L)"],
        [
            [
                f'<code>{html.escape(r["key"])}</code>',
                str(r["k"]),
                r["rms"],
                r["chi2_red"],
                r["daic"],
                r["daic_eff"],
                html.escape(r["geom"]),
            ]
            for r in t["forward_model"]
        ],
        numeric_cols={1, 2, 3, 4, 5},
    )

    cl_html = render_table(
        "tbl-cl",
        "Closed-loop threshold-free boundary re-extraction on observed and synthetic renders",
        ["Image / render", "C (°)", "D (°)", "Near b/a", "A RMS", "B 6-anc.", "c2c (°)", "Shift (px)"],
        [
            [
                f'<strong>{html.escape(r["key"])}</strong>' if r["key"] == "Observed DRXX" else f'<code>{html.escape(r["key"])}</code>',
                r["c_deg"],
                r["d_deg"],
                r["ba"],
                r["a_rms"],
                r["b_6anc"],
                r["c2c"],
                r["shift"],
            ]
            for r in t["closed_loop"]
        ],
        numeric_cols={1, 2, 3, 4, 5, 6, 7},
        highlight_row=0,
    )

    rgb_html = render_table(
        "tbl-rgb",
        f"Joint 3-band RGB spectral reflectance fits ({f['rgb_n_total']} valid pixel-band values)",
        ["3D geometry", "χ²_red (H₁)", "ΔAIC", "ΔAIC_eff", "Obj R/B", "Soil R/B", "Obj/Soil (R, G, B; G=1)"],
        [
            [
                f'<code>{html.escape(r["key"])}</code>',
                r["chi2_red"],
                r["daic"],
                r["daic_eff"],
                r["obj_rb"],
                r["soil_rb"],
                f'<code>{html.escape(r["rel_rgb"])}</code>',
            ]
            for r in t["rgb"]
        ],
        numeric_cols={1, 2, 3, 4, 5},
    )

    stereo_html = render_table(
        "tbl-stereo",
        "Zero-shape-refit Mastcam-34 left-camera stereo projections (boresight-aligned)",
        ["Right-camera model", "F1 r", "F1 RMS", "F2 r", "F2 RMS", "F1 shift (px)", "F2 shift (px)"],
        [
            [
                f'<code>{html.escape(r["key"])}</code>',
                r["f1_r"],
                r["f1_rms"],
                r["f2_r"],
                r["f2_rms"],
                f'<code>{html.escape(r["f1_sh"])}</code>',
                f'<code>{html.escape(r["f2_sh"])}</code>',
            ]
            for r in t["stereo"]
        ],
        numeric_cols={1, 2, 3, 4},
    )

    dl_rows = []
    for d in facts_data["downloads"]:
        fname = html.escape(d["filename"])
        dl_rows.append([
            f'<a href="/downloads/{fname}" download>{fname}</a>',
            html.escape(d["description"]),
            html.escape(d["size_human"]),
            f'<code>{html.escape(d["sha256_short"])}…</code>',
        ])
    dl_html = render_table(
        "tbl-downloads",
        f"Verified archive downloads (v{f['version']}, matching SHA256SUMS)",
        ["File", "Description", "Size", "SHA-256 (prefix)"],
        dl_rows,
        numeric_cols={2},
    )

    # Accessible screen-reader summary table for explorer stations
    st_rows = []
    for fam, label in (
        ("A", "Near arc (sunlit rim)"),
        ("B", "Far arc (partially buried)"),
        ("C", "Upper longitudinal edge"),
        ("D", "Lower soil transition (excluded)"),
    ):
        pts = stations_data["stations"][fam]
        mean_c = sum(p["contrast"] for p in pts) / len(pts)
        mean_sq = sum(p["sigma_q"] for p in pts) / len(pts)
        st_rows.append([
            f"Family {fam}",
            label,
            str(len(pts)),
            f"{mean_sq:.3f}",
            f"{mean_c:.4f}",
        ])
    stations_summary_html = render_table(
        "tbl-stations-summary",
        "Summary of the 111 measured boundary stations displayed in the interactive explorer",
        ["Family", "Description", "Stations", "Mean σ_q (px)", "Mean ΔI (rad)"],
        st_rows,
        numeric_cols={2, 3, 4},
    )

    return {
        "TABLE_CONIC": conic_html,
        "TABLE_PRED": pred_html,
        "TABLE_FM": fm_html,
        "TABLE_CL": cl_html,
        "TABLE_RGB": rgb_html,
        "TABLE_STEREO": stereo_html,
        "TABLE_DOWNLOADS": dl_html,
        "TABLE_STATIONS_SUMMARY": stations_summary_html,
    }


def inject_facts(html_text: str, facts: dict[str, str]) -> str:
    """Replace `{{FACT:key}}` and `<tag ... data-fact="key">...</tag>` from facts.json."""
    # First replace plain tokens `{{FACT:key}}`
    def _repl_token(m: re.Match) -> str:
        key = m.group(1)
        if key not in facts:
            raise KeyError(f"Unknown fact token: {key}")
        return html.escape(facts[key])

    out = re.sub(r"\{\{FACT:([a-z0-9_]+)\}\}", _repl_token, html_text)

    # Populate `<span data-fact="key">...</span>` (or any inline tag with data-fact)
    def _repl_elem(m: re.Match) -> str:
        open_tag, key, close_tag = m.group(1), m.group(2), m.group(3)
        if key not in facts:
            raise KeyError(f"Unknown data-fact key: {key}")
        return f"{open_tag}{html.escape(facts[key])}{close_tag}"

    out = re.sub(
        r'(<[a-z0-9]+\b[^>]*\bdata-fact="([a-z0-9_]+)"[^>]*>).*?(</[a-z0-9]+>)',
        _repl_elem,
        out,
        flags=re.S,
    )
    return out


def update_netlify_csp() -> str:
    """Compute exact SHA-256 CSP hash of FOUC_SCRIPT and write it into netlify.toml."""
    digest_b64 = base64.b64encode(hashlib.sha256(FOUC_SCRIPT.encode("utf-8")).digest()).decode("ascii")
    csp_hash = f"sha256-{digest_b64}"
    text = NETLIFY_TOML.read_text(encoding="utf-8")
    updated = re.sub(r"'(__FOUC_SCRIPT_HASH__|sha256-[A-Za-z0-9+/=]+)'", f"'{csp_hash}'", text)
    NETLIFY_TOML.write_text(updated, encoding="utf-8", newline="\n")
    return csp_hash


def main() -> None:
    facts_data = json.loads((PUBLIC_DIR / "data" / "facts.json").read_text(encoding="utf-8"))
    stations_data = json.loads((PUBLIC_DIR / "data" / "stations.json").read_text(encoding="utf-8"))
    facts = facts_data["facts"]

    assets = content_hash_assets()
    csp_hash = update_netlify_csp()
    tables = build_tables(facts_data, stations_data)
    layout = (SRC_DIR / "partials" / "layout.html").read_text(encoding="utf-8")

    nav_items = [
        ("/", "Overview"),
        ("/findings/", "Findings"),
        ("/explorer/", "Explorer"),
        ("/limitations/", "Limitations"),
        ("/method/", "Method"),
        ("/data/", "Data &amp; Cite"),
    ]

    for page in PAGES:
        body = (SRC_DIR / "pages" / page["src"]).read_text(encoding="utf-8")
        nav_links = []
        for href, label in nav_items:
            current = ' aria-current="page"' if page["nav"] == href else ""
            nav_links.append(f'<li><a href="{href}"{current}>{label}</a></li>')
        nav_html = "\n          ".join(nav_links)

        doc = layout
        doc = doc.replace("{{TITLE}}", html.escape(page["title"]))
        doc = doc.replace("{{DESCRIPTION}}", html.escape(page["description"]))
        doc = doc.replace("{{ROUTE}}", page["route"])
        doc = doc.replace("{{FOUC_SCRIPT}}", FOUC_SCRIPT)
        doc = doc.replace("{{EXTRA_HEAD}}", page["extra_head"])
        doc = doc.replace("{{EXTRA_SCRIPTS}}", page["extra_scripts"])
        doc = doc.replace("{{NAV_ITEMS}}", nav_html)
        doc = doc.replace("{{CONTENT}}", body)

        for t_key, t_html in tables.items():
            doc = doc.replace(f"{{{{{t_key}}}}}", t_html)

        for a_name, a_url in assets.items():
            doc = doc.replace(f"{{{{ASSET:{a_name}}}}}", a_url)

        doc = inject_facts(doc, facts)

        # Ensure no unresolved template tokens remain
        leftover = re.findall(r"\{\{[A-Z0-9_:.]+\}\}", doc)
        if leftover:
            raise RuntimeError(f"Unresolved template placeholders in {page['out']}: {leftover}")

        out_path = PUBLIC_DIR / page["out"]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(doc, encoding="utf-8", newline="\n")

    # Write robots.txt & sitemap.xml
    (PUBLIC_DIR / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n",
        encoding="utf-8",
        newline="\n",
    )
    sitemap_urls = [p["route"] for p in PAGES if p["route"] != "/404.html"]
    sitemap_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for r in sitemap_urls:
        sitemap_lines.append(f"  <url><loc>{r}</loc><lastmod>{facts['date_released']}</lastmod></url>")
    sitemap_lines.append("</urlset>")
    (PUBLIC_DIR / "sitemap.xml").write_text("\n".join(sitemap_lines) + "\n", encoding="utf-8", newline="\n")

    print(f"[build] Built {len(PAGES)} HTML pages into public/ (CSP FOUC hash: {csp_hash}).")


if __name__ == "__main__":
    main()
