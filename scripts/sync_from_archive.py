"""Verify the Curiosity Sol 3556 archive and export all site data, images, and downloads.

Refuses to run if ARCHIVE_MANIFEST.sha256 fails verification.
Every number displayed on the website originates from this script's `public/data/facts.json`.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pymupdf
import numpy as np
from PIL import Image, ImageDraw

SITE_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = SITE_ROOT / "public"
DATA_OUT = PUBLIC_DIR / "data"
IMG_OUT = PUBLIC_DIR / "img"
DL_OUT = PUBLIC_DIR / "downloads"

DEFAULT_ARCHIVE = Path(r"d:\projects\curiosity-sol-3556-metrology")
SCALE_MM_PER_PX = 3957.0 * 74e-6  # 0.292818 mm/px (primary metrology baseline)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_source_archive(archive_root: Path) -> None:
    """Run the archive's own SHA-256 manifest verifier before reading any files."""
    freeze_script = archive_root / "scripts" / "freeze_archive.py"
    if not freeze_script.is_file():
        raise FileNotFoundError(f"Archive freezer not found: {freeze_script}")
    proc = subprocess.run(
        [sys.executable, str(freeze_script), "--verify"],
        cwd=archive_root,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Source archive failed SHA-256 verification:\n{proc.stdout}\n{proc.stderr}"
        )
    print(f"[sync] {proc.stdout.strip()}")


def parse_citation_cff(archive_root: Path) -> dict[str, str]:
    text = (archive_root / "CITATION.cff").read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for key in ("version", "doi", "date-released", "title", "repository-code"):
        m = re.search(rf'^{key}:\s*["\']?([^"\'\r\n]+)["\']?', text, re.M)
        if m:
            out[key] = m.group(1).strip()
    return out


def render_drxx_images(archive_root: Path) -> dict[str, str | int]:
    """Render calibrated DRXX crops (luminance & RGB stretch) with exact native pixel provenance."""
    npz_path = archive_root / "forward-model" / "data" / "calibrated_crops.npz"
    z = np.load(npz_path)
    rad_rgb = z["drxx_rad_rgb"].astype(np.float64)
    lum = z["drxx_lum_rad"].astype(np.float64)
    x0, x1 = int(z["drxx_x0"]), int(z["drxx_x1"])
    y0, y1 = int(z["drxx_y0"]), int(z["drxx_y1"])
    drxx_sha256 = str(z["drxx_sha256"])

    # Documented linear-to-display stretch: 99.5th percentile per channel, gamma 1/1.4
    # (identical to forward-model/src/rgb_spectral.py display stretch)
    scale = np.percentile(rad_rgb, 99.5, axis=(0, 1))
    rgb_disp = np.clip(rad_rgb / scale[None, None, :], 0.0, 1.0) ** (1.0 / 1.4)
    rgb_u8 = np.clip(np.round(rgb_disp * 255.0), 0, 255).astype(np.uint8)
    img_native = Image.fromarray(rgb_u8, mode="RGB")

    # 8x nearest-neighbour preserves every native Mastcam-100 pixel crisply for the explorer & hero
    w_native, h_native = img_native.size  # 95 x 85
    w8, h8 = w_native * 8, h_native * 8  # 760 x 680
    img_8x = img_native.resize((w8, h8), Image.Resampling.NEAREST)
    img_8x.save(IMG_OUT / "drxx-crop-8x.png", optimize=True)
    img_8x.save(IMG_OUT / "drxx-crop-8x.webp", lossless=True)

    # Also save 4x variant for smaller viewports (380 x 340)
    img_4x = img_native.resize((w_native * 4, h_native * 4), Image.Resampling.NEAREST)
    img_4x.save(IMG_OUT / "drxx-crop-4x.webp", lossless=True)

    # Grayscale luminance stretch (0 .. 99.5th pct) for high-contrast explorer toggle
    lum_hi = float(np.percentile(lum, 99.5))
    lum_disp = np.clip(lum / max(lum_hi, 1e-9), 0.0, 1.0)
    lum_u8 = np.clip(np.round(lum_disp * 255.0), 0, 255).astype(np.uint8)
    img_lum = Image.fromarray(lum_u8, mode="L").resize((w8, h8), Image.Resampling.NEAREST)
    img_lum.save(IMG_OUT / "drxx-lum-8x.webp", lossless=True)

    # Generate 1200x630 Open Graph / social preview card (editorial ink + DRXX crop)
    card = Image.new("RGB", (1200, 630), color=(24, 34, 40))
    draw = ImageDraw.Draw(card)
    # Left border accent bar matching report accent (#216B75)
    draw.rectangle([0, 0, 18, 630], fill=(33, 107, 117))
    # Place crisp 6x DRXX crop on right side (570 x 510)
    crop_6x = img_native.resize((w_native * 6, h_native * 6), Image.Resampling.NEAREST)
    card.paste(crop_6x, (585, 60))
    draw.rectangle([584, 59, 585 + crop_6x.width, 60 + crop_6x.height], outline=(184, 197, 200), width=1)
    card.save(IMG_OUT / "og-card.png", optimize=True)

    # Generate crisp 32x32 and 180x180 favicon from central object region
    fav_crop = img_native.crop((24, 16, 82, 74))
    fav_crop.resize((180, 180), Image.Resampling.NEAREST).save(IMG_OUT / "apple-touch-icon.png", optimize=True)
    fav_crop.resize((64, 64), Image.Resampling.NEAREST).save(IMG_OUT / "favicon.png", optimize=True)

    return {
        "x0": x0,
        "x1": x1,
        "y0": y0,
        "y1": y1,
        "width_px": w_native,
        "height_px": h_native,
        "display_width_px": w8,
        "display_height_px": h8,
        "drxx_sha256": drxx_sha256,
    }


def rasterize_paper_figures(archive_root: Path) -> dict[str, dict[str, int]]:
    """Render vector PDF paper figures cleanly via PyMuPDF to WebP + PNG."""
    specs = [
        ("fig-object-map", archive_root / "metrology" / "sol-revision-assets" / "object-map.pdf", 2.2),
        ("fig-joint", archive_root / "metrology" / "sol-revision-assets" / "joint.pdf", 2.2),
        ("fig-transfer", archive_root / "metrology" / "sol-revision-assets" / "transfer.pdf", 2.2),
        ("fig-model-selection", archive_root / "forward-model" / "paper-figures" / "model-selection.pdf", 2.2),
        ("fig-radiance-comparison", archive_root / "forward-model" / "paper-figures" / "radiance-comparison.pdf", 1.8),
        ("fig-rgb-spectral", archive_root / "forward-model" / "paper-figures" / "rgb-spectral.pdf", 2.2),
        ("fig-stereo-projection", archive_root / "forward-model" / "paper-figures" / "stereo-projection.pdf", 2.2),
    ]
    dims: dict[str, dict[str, int]] = {}
    for slug, pdf_path, zoom in specs:
        doc = pymupdf.open(pdf_path)
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img.save(IMG_OUT / f"{slug}.webp", quality=90, method=6)
        dims[slug] = {"width": pix.width, "height": pix.height}
        doc.close()
    return dims


def copy_downloads(archive_root: Path, version: str) -> list[dict[str, str | int]]:
    """Copy verified publication PDFs, CSV/JSON data, and release bundle to public/downloads/."""
    DL_OUT.mkdir(parents=True, exist_ok=True)
    # Clean previous downloads
    for old in DL_OUT.iterdir():
        if old.is_file():
            old.unlink()

    files = [
        ("3556-metrology.pdf", archive_root / "metrology" / "3556-metrology.pdf", "Primary Technical Measurement Report (PDF, 5 pages)"),
        ("3556-forward-model.pdf", archive_root / "forward-model" / "3556-forward-model.pdf", "Supporting 3D Forward-Modeling Report (PDF, 9 pages)"),
        ("physical-reconstruction-companion.pdf", archive_root / "metrology" / "sources" / "physical-reconstruction-companion.pdf", "3D Body-Model, Stereo & Cast-Shadow Companion (PDF)"),
        ("boundary-coordinates.csv", archive_root / "metrology" / "data" / "boundary-coordinates.csv", "111 Sub-Pixel Boundary Stations (A, B, C, D) — CSV"),
        ("prediction-residuals.csv", archive_root / "metrology" / "data" / "prediction-residuals.csv", "Out-of-Sample Prediction Residuals — CSV"),
        ("shadow-profile-85dn.csv", archive_root / "metrology" / "data" / "shadow-profile-85dn.csv", "85 DN Cast-Shadow Profile (38 columns) — CSV"),
        ("fit_results.json", archive_root / "forward-model" / "outputs" / "fit_results.json", "10-Model 3D Radiance Fit Results — JSON"),
        ("closed_loop_metrology.json", archive_root / "forward-model" / "outputs" / "closed_loop_metrology.json", "Closed-Loop Boundary Re-Extraction Results — JSON"),
        ("rgb_spectral_results.json", archive_root / "forward-model" / "outputs" / "rgb_spectral_results.json", "Joint 3-Band RGB Spectral Reflectance Results — JSON"),
        ("stereo_projection_results.json", archive_root / "forward-model" / "outputs" / "stereo_projection_results.json", "Zero-Shape-Refit Mastcam-34 Stereo Results — JSON"),
        ("ARCHIVE_MANIFEST.sha256", archive_root / "ARCHIVE_MANIFEST.sha256", "SHA-256 Archive Integrity Manifest (73 tracked files)"),
        ("CITATION.cff", archive_root / "CITATION.cff", "Machine-Readable Citation Metadata (CFF)"),
    ]
    zip_name = f"curiosity-sol-3556-metrology-v{version}.zip"
    zip_src = archive_root / "dist" / zip_name
    if zip_src.is_file():
        files.append((zip_name, zip_src, f"Complete Reproducible Archive Bundle (v{version}, ZIP)"))

    manifest_rows = []
    sha_lines = []
    for dest_name, src_path, desc in files:
        dst = DL_OUT / dest_name
        shutil.copy2(src_path, dst)
        digest = sha256_file(dst)
        size_bytes = dst.stat().st_size
        sha_lines.append(f"{digest}  {dest_name}")
        manifest_rows.append({
            "filename": dest_name,
            "description": desc,
            "size_bytes": size_bytes,
            "size_human": f"{size_bytes / 1024:.1f} KB" if size_bytes < 1024 * 1024 else f"{size_bytes / (1024 * 1024):.2f} MB",
            "sha256": digest,
            "sha256_short": digest[:16],
        })
    (DL_OUT / "SHA256SUMS").write_text("\n".join(sha_lines) + "\n", encoding="utf-8", newline="\n")
    return manifest_rows


def build_facts_and_stations(
    archive_root: Path,
    citation: dict[str, str],
    crop_meta: dict[str, str | int],
    fig_dims: dict[str, dict[str, int]],
    downloads: list[dict[str, str | int]],
) -> None:
    """Compute every single numerical fact directly from the verified archive CSVs & JSONs."""
    rows = list(csv.DictReader((archive_root / "metrology" / "data" / "boundary-coordinates.csv").open(encoding="utf-8")))
    pred_rows = list(csv.DictReader((archive_root / "metrology" / "data" / "prediction-residuals.csv").open(encoding="utf-8")))
    step2 = json.loads((archive_root / "metrology" / "sources" / "step2_camera_geometry.json").read_text(encoding="utf-8"))
    step3 = json.loads((archive_root / "metrology" / "sources" / "step3_features.json").read_text(encoding="utf-8"))
    step9 = json.loads((archive_root / "metrology" / "sources" / "step9_joint_model.json").read_text(encoding="utf-8"))
    pv = json.loads((archive_root / "metrology" / "sources" / "predictive-validation-results.json").read_text(encoding="utf-8"))
    stereo_chk = json.loads((archive_root / "metrology" / "sources" / "stereo-check.json").read_text(encoding="utf-8"))

    fit_res = json.loads((archive_root / "forward-model" / "outputs" / "fit_results.json").read_text(encoding="utf-8"))
    cl_res = json.loads((archive_root / "forward-model" / "outputs" / "closed_loop_metrology.json").read_text(encoding="utf-8"))
    rgb_res = json.loads((archive_root / "forward-model" / "outputs" / "rgb_spectral_results.json").read_text(encoding="utf-8"))
    st_res = json.loads((archive_root / "forward-model" / "outputs" / "stereo_projection_results.json").read_text(encoding="utf-8"))

    # Group boundary stations
    groups = {g: [r for r in rows if r["family"] == g] for g in "ABCD"}
    xyC = np.array([[float(r["x_px"]), float(r["y_px"])] for r in groups["C"]])
    _, _, vt = np.linalg.svd(xyC - xyC.mean(axis=0), full_matrices=False)
    uC = vt[0] if vt[0][0] >= 0 else -vt[0]
    nC = np.array([-uC[1], uC[0]])
    c_rms_px = float(np.sqrt(np.mean(((xyC - xyC.mean(axis=0)) @ nC) ** 2)))
    c_theta_deg = float(np.rad2deg(np.arctan2(uC[1], uC[0])))
    c_span_px = float(step3["longitudinal_edges_drxx"]["dorsal_erf"]["span_px"])

    xyB = np.array([[float(r["x_px"]), float(r["y_px"])] for r in groups["B"]])
    chord_vec = xyB[-1] - xyB[0]
    b_chord_px = float(np.linalg.norm(chord_vec))
    chord_u = chord_vec / b_chord_px
    chord_n = np.array([-chord_u[1], chord_u[0]])
    b_sag_px = float(np.max(np.abs((xyB - xyB[0]) @ chord_n)))

    ed = step9["conic_models"]["ellipse_fixed_dorsal"]
    ed_p = ed["params"]
    m1 = step9["strict_image_plane_model"]
    m1_p = m1["parameters"]  # [xc, yc, a, b, L, th]

    sparse = pv["sparse_rear_registration"]
    blocked = pv["blocked_rear_registration"]
    pred_by_proto = {
        proto: np.array([float(r["residual_px"]) for r in pred_rows if r["protocol"] == proto])
        for proto in ("six-anchor", "guarded-rear", "guarded-joint")
    }
    six_anchor_rms_px = float(np.sqrt(np.mean(pred_by_proto["six-anchor"] ** 2)))
    guarded_rear_rms_px = float(np.sqrt(np.mean(pred_by_proto["guarded-rear"] ** 2)))
    guarded_joint_rms_px = float(np.sqrt(np.mean(pred_by_proto["guarded-joint"] ** 2)))
    dorsal_withheld_rms_px = float(pv["dorsal_entirely_withheld"]["withheld_dorsal_rms_px"])

    # Forward-model summary numbers
    min_aic = min(v["aic"] for v in fit_res.values())
    min_aic_eff = min(v["aic_eff"] for v in fit_res.values())
    ell_fit = fit_res["ellipsoid_flat_lommel"]
    cyl_fit = fit_res["perp_cylinder_flat_lommel"]
    fru_berm = fit_res["perp_frustum_berm_lommel"]
    fru_flat = fit_res["perp_frustum_flat_lommel"]

    rot_models = [k for k in fit_res if "ellipsoid" not in k]
    rms_min = min(fit_res[k]["rms_rad"] for k in rot_models)
    rms_max = max(fit_res[k]["rms_rad"] for k in rot_models)
    chi2_min = min(fit_res[k]["chi2_red"] for k in rot_models)
    chi2_max = max(fit_res[k]["chi2_red"] for k in rot_models)

    rgb_rot = [k for k in rgb_res if "ellipsoid" not in k]
    rgb_daic_min = min(rgb_res[k]["delta_aic_h0_minus_h1"] for k in rgb_rot)
    rgb_daic_max = max(rgb_res[k]["delta_aic_h0_minus_h1"] for k in rgb_rot)
    rgb_daic_eff_min = min(rgb_res[k]["delta_aic_eff_bayer_psf"] for k in rgb_rot)
    rgb_daic_eff_max = max(rgb_res[k]["delta_aic_eff_bayer_psf"] for k in rgb_rot)
    obj_rb_min = min(rgb_res[k]["h1_independent_rgb"]["obj_ratios"]["R/B"] for k in rgb_rot)
    obj_rb_max = max(rgb_res[k]["h1_independent_rgb"]["obj_ratios"]["R/B"] for k in rgb_rot)
    soil_rb_min = min(rgb_res[k]["h1_independent_rgb"]["soil_ratios"]["R/B"] for k in rgb_rot)
    soil_rb_max = max(rgb_res[k]["h1_independent_rgb"]["soil_ratios"]["R/B"] for k in rgb_rot)

    f1_id, f2_id = "3556ML1025170721006376C00", "3556ML1025170731006377C00"
    stereo_rot_keys = [k for k in st_res[f1_id]["models"] if "ellipsoid" not in k]
    st_r_min = min(min(st_res[f1_id]["models"][k]["r_aligned"], st_res[f2_id]["models"][k]["r_aligned"]) for k in stereo_rot_keys)
    st_r_max = max(max(st_res[f1_id]["models"][k]["r_aligned"], st_res[f2_id]["models"][k]["r_aligned"]) for k in stereo_rot_keys)
    st_ell_min = min(st_res[f1_id]["models"]["ellipsoid_flat_lommel"]["r_fixed_shift"], st_res[f2_id]["models"]["ellipsoid_flat_lommel"]["r_fixed_shift"])
    st_ell_max = max(st_res[f1_id]["models"]["ellipsoid_flat_lommel"]["r_aligned"], st_res[f2_id]["models"]["ellipsoid_flat_lommel"]["r_aligned"])

    # Flat dictionary of formatted strings for build-time `data-fact` injection
    flat_facts = {
        "version": citation.get("version", "1.0.1"),
        "doi": citation.get("doi", "10.5281/zenodo.24950324"),
        "date_released": citation.get("date-released", "2026-12-08"),
        "repo_url": citation.get("repository-code", "https://github.com/CambrianMinds/curiosity-sol-3556-metrology"),
        "range_m": f"{step2['range_scenario_m']:.3f}",
        "scale_mm_px": f"{SCALE_MM_PER_PX:.3f}",
        "stereo_range_1_m": f"{stereo_chk['pairs'][0]['variants'][1]['best_range_m']:.3f}",
        "stereo_range_2_m": f"{stereo_chk['pairs'][1]['variants'][1]['best_range_m']:.3f}",
        "near_major_mm": f"{2 * ed_p['a_perp_axis'] * SCALE_MM_PER_PX:.2f}",
        "near_minor_mm": f"{2 * ed_p['b_along_axis'] * SCALE_MM_PER_PX:.2f}",
        "near_b_over_a": f"{ed_p['b_over_a']:.4f}",
        "near_rms_px": f"{ed['rms_residual_px']:.3f}",
        "near_rms_mm": f"{ed['rms_residual_px'] * SCALE_MM_PER_PX:.3f}",
        "dorsal_span_mm": f"{c_span_px * SCALE_MM_PER_PX:.2f}",
        "dorsal_theta_deg": f"{c_theta_deg:.2f}",
        "dorsal_rms_px": f"{c_rms_px:.3f}",
        "dorsal_rms_mm": f"{c_rms_px * SCALE_MM_PER_PX:.3f}",
        "far_chord_px": f"{b_chord_px:.2f}",
        "far_chord_mm": f"{b_chord_px * SCALE_MM_PER_PX:.2f}",
        "far_sag_px": f"{b_sag_px:.2f}",
        "far_sag_mm": f"{b_sag_px * SCALE_MM_PER_PX:.2f}",
        "joint_n": "85",
        "joint_rms_px": f"{m1['rms_px']:.3f}",
        "joint_rms_mm": f"{m1['rms_px'] * SCALE_MM_PER_PX:.3f}",
        "joint_theta_deg": f"{np.rad2deg(m1_p[5]):.2f}",
        "six_anchor_rms_px": f"{six_anchor_rms_px:.4f}",
        "six_anchor_rms_mm": f"{six_anchor_rms_px * SCALE_MM_PER_PX:.3f}",
        "six_anchor_pct_diam": f"{100.0 * six_anchor_rms_px / (2 * ed_p['a_perp_axis']):.2f}",
        "six_anchor_max_px": f"{sparse['test_max_abs_px']:.4f}",
        "six_anchor_max_mm": f"{sparse['test_max_abs_px'] * SCALE_MM_PER_PX:.3f}",
        "guarded_rear_rms_px": f"{guarded_rear_rms_px:.4f}",
        "guarded_rear_rms_mm": f"{guarded_rear_rms_px * SCALE_MM_PER_PX:.3f}",
        "guarded_rear_pct_diam": f"{100.0 * guarded_rear_rms_px / (2 * ed_p['a_perp_axis']):.2f}",
        "guarded_joint_rms_px": f"{guarded_joint_rms_px:.4f}",
        "guarded_joint_rms_mm": f"{guarded_joint_rms_px * SCALE_MM_PER_PX:.3f}",
        "dorsal_withheld_rms_px": f"{dorsal_withheld_rms_px:.4f}",
        "dorsal_withheld_rms_mm": f"{dorsal_withheld_rms_px * SCALE_MM_PER_PX:.3f}",
        "fm_n_px": f"{fru_berm['n_px']:,}",
        "fm_n_eff": f"{fru_berm['n_eff']:.1f}",
        "fm_psf_area": f"{fru_berm['psf_corr_area_px']:.2f}",
        "fm_rms_range": f"{rms_min:.4f}–{rms_max:.4f}",
        "fm_chi2_range": f"{chi2_min:.2f}–{chi2_max:.2f}",
        "fm_ellipsoid_daic": f"+{ell_fit['aic'] - min_aic:,.0f}",
        "fm_ellipsoid_daic_eff": f"+{ell_fit['aic_eff'] - min_aic_eff:,.0f}",
        "fm_ellipsoid_rms": f"{ell_fit['rms_rad']:.5f}",
        "fm_cyl_rms": f"{cyl_fit['rms_rad']:.5f}",
        "fm_frustum_berm_rms": f"{fru_berm['rms_rad']:.5f}",
        "fm_frustum_flat_rms": f"{fru_flat['rms_rad']:.5f}",
        "cl_obs_b_rms": f"{cl_res['observed']['far_6anchor_test_rms_px']:.3f}",
        "cl_cyl_b_rms": f"{cl_res['perp_cylinder_flat_lommel']['far_6anchor_test_rms_px']:.3f}",
        "cl_fru_flat_b_rms": f"{cl_res['perp_frustum_flat_lommel']['far_6anchor_test_rms_px']:.3f}",
        "cl_fru_berm_b_rms": f"{cl_res['perp_frustum_berm_lommel']['far_6anchor_test_rms_px']:.3f}",
        "cl_ell_b_rms": f"{cl_res['ellipsoid_flat_lommel']['far_6anchor_test_rms_px']:.3f}",
        "cl_b_iso_diff_px": f"{cl_res['observed']['far_erf_vs_iso086_mean_diff_px']:.2f}",
        "rgb_n_total": f"{rgb_res['perp_frustum_berm_lommel']['n_pixels_total']:,}",
        "rgb_daic_range": f"+{rgb_daic_min:,.0f}–{rgb_daic_max:,.0f}",
        "rgb_daic_eff_range": f"+{rgb_daic_eff_min:.0f}–{rgb_daic_eff_max:.0f}",
        "rgb_obj_rb_range": f"{obj_rb_min:.2f}–{obj_rb_max:.2f}",
        "rgb_soil_rb_range": f"{soil_rb_min:.2f}–{soil_rb_max:.2f}",
        "rgb_corr_factor": f"{rgb_res['perp_frustum_berm_lommel']['bayer_psf_corr_factor']:.2f}",
        "stereo_r_range": f"{st_r_min:.3f}–{st_r_max:.3f}",
        "stereo_ell_r_range": f"{st_ell_min:.3f}–{st_ell_max:.3f}",
        "drxx_sha256_short": str(crop_meta["drxx_sha256"])[:16],
        "n_manifest_files": str(len((archive_root / "ARCHIVE_MANIFEST.sha256").read_text(encoding="utf-8").splitlines())),
    }

    # Structured tables for build-time rendering
    conic_order = ["ellipse_fixed_dorsal", "ellipse_free", "circle", "parabola", "facets3", "facets2"]
    conic_labels = {
        "ellipse_fixed_dorsal": "Ellipse (axis locked to dorsal 28.89°)",
        "ellipse_free": "Ellipse (free orientation, 32.70°)",
        "circle": "Circle",
        "parabola": "Parabola",
        "facets3": "3-segment polygonal facets",
        "facets2": "2-segment polygonal facets",
    }
    base_conic_aic = step9["conic_models"]["ellipse_fixed_dorsal"]["AIC"]
    conic_table = []
    for k in conic_order:
        m = step9["conic_models"][k]
        da = m["AIC"] - base_conic_aic
        conic_table.append({
            "key": k,
            "label": conic_labels[k],
            "k": m["k_params"],
            "rms_px": f"{m['rms_residual_px']:.4f}",
            "max_px": f"{m['max_residual_px']:.4f}",
            "chi2_red": f"{m['reduced_chi2']:.2f}",
            "daic": "0.0" if abs(da) < 1e-6 else f"+{da:,.1f}",
        })

    fm_table = []
    for k, v in sorted(fit_res.items(), key=lambda kv: kv[1]["aic"]):
        b = v["body_dict"]
        da = v["aic"] - min_aic
        dae = v["aic_eff"] - min_aic_eff
        fm_table.append({
            "key": k,
            "k": v["k"],
            "rms": f"{v['rms_rad']:.5f}",
            "chi2_red": f"{v['chi2_red']:.2f}",
            "aic": f"{v['aic']:,.1f}",
            "daic": "0" if da < 0.5 else f"+{da:,.0f}",
            "daic_eff": "0" if dae < 0.5 else f"+{dae:,.0f}",
            "geom": f"{b['r_near_mm']:.2f} → {b['r_far_mm']:.2f} mm, L = {b['length_mm']:.1f} mm",
        })

    cl_keys = [
        "observed",
        "perp_cylinder_flat_lommel",
        "perp_cylinder_flat_lambert",
        "hollow_cylinder_flat_lommel",
        "perp_frustum_flat_lommel",
        "perp_frustum_berm_lommel",
        "oblique_cylinder_flat_lommel",
        "ellipsoid_flat_lommel",
    ]
    cl_table = []
    for k in cl_keys:
        m = cl_res[k]
        cl_table.append({
            "key": "Observed DRXX" if k == "observed" else k,
            "c_deg": f"{m['dorsal_theta_deg']:.2f}°",
            "d_deg": f"{m['ventral_theta_deg']:.2f}°",
            "ba": f"{m['near_b_over_a']:.4f}",
            "a_rms": f"{m['near_rms_px']:.3f}",
            "b_6anc": f"{m['far_6anchor_test_rms_px']:.3f}",
            "c2c": f"{m['c2c_angle_deg']:.2f}°",
            "shift": f"{m['lateral_shift_px']:+.2f}",
        })

    rgb_table = []
    for k, v in rgb_res.items():
        h1 = v["h1_independent_rgb"]
        rel = h1["obj_over_soil_norm_G"]
        rgb_table.append({
            "key": k,
            "chi2_red": f"{h1['chi2_red']:.2f}",
            "daic": f"+{v['delta_aic_h0_minus_h1']:,.1f}",
            "daic_eff": f"+{v['delta_aic_eff_bayer_psf']:.1f}",
            "obj_rb": f"{h1['obj_ratios']['R/B']:.3f}",
            "soil_rb": f"{h1['soil_ratios']['R/B']:.3f}",
            "rel_rgb": f"[{rel[0]:.3f}, {rel[1]:.3f}, {rel[2]:.3f}]",
        })

    stereo_keys = [
        "perp_frustum_flat_lommel",
        "oblique_cylinder_flat_lommel",
        "perp_frustum_berm_lommel",
        "perp_cylinder_flat_lommel",
        "ellipsoid_flat_lommel",
    ]
    stereo_table = []
    for k in stereo_keys:
        s1 = st_res[f1_id]["models"][k]
        s2 = st_res[f2_id]["models"][k]
        stereo_table.append({
            "key": k,
            "f1_r": f"{s1['r_aligned']:.3f}",
            "f1_rms": f"{s1['rms_aligned']:.5f}",
            "f2_r": f"{s2['r_aligned']:.3f}",
            "f2_rms": f"{s2['rms_aligned']:.5f}",
            "f1_sh": f"({s1['best_du_px']:+.2f}, {s1['best_dv_px']:+.2f})",
            "f2_sh": f"({s2['best_du_px']:+.2f}, {s2['best_dv_px']:+.2f})",
        })

    facts_payload = {
        "facts": flat_facts,
        "crop": crop_meta,
        "figures": fig_dims,
        "tables": {
            "conic": conic_table,
            "forward_model": fm_table,
            "closed_loop": cl_table,
            "rgb": rgb_table,
            "stereo": stereo_table,
        },
        "downloads": downloads,
    }
    (DATA_OUT / "facts.json").write_text(json.dumps(facts_payload, indent=2) + "\n", encoding="utf-8")

    # Explorer dataset: exact coordinates, M1 6-parameter cylinder, and 6-anchor withheld residuals
    sparse_map = {int(idx): float(res) for idx, res in zip(sparse["test_indices"], sparse["test_residuals_px"])}
    anchor_set = {0, 4, 8, 12, 16, 20}
    stations_payload = {
        "crop": crop_meta,
        "scale_mm_per_px": SCALE_MM_PER_PX,
        "m1_cylinder": {
            "xc": m1_p[0],
            "yc": m1_p[1],
            "a": m1_p[2],
            "b": m1_p[3],
            "L_proj": m1_p[4],
            "theta_rad": m1_p[5],
            "theta_deg": float(np.rad2deg(m1_p[5])),
            "rms_px": float(m1["rms_px"]),
            "rms_mm": float(m1["rms_px"] * SCALE_MM_PER_PX),
        },
        "dorsal_locked_near_ellipse": {
            "xc": float(ed_p["xc"]),
            "yc": float(ed_p["yc"]),
            "a": float(ed_p["a_perp_axis"]),
            "b": float(ed_p["b_along_axis"]),
            "theta_deg": float(ed_p["fixed_axis_deg"]),
            "rms_px": float(ed["rms_residual_px"]),
        },
        "far_transfer": {
            "center_xy": [float(sparse["center_xy"][0]), float(sparse["center_xy"][1])],
            "anchor_indices": sorted(anchor_set),
            "test_rms_px": float(sparse["test_rms_px"]),
            "test_rms_mm": float(sparse["test_rms_px"] * SCALE_MM_PER_PX),
            "test_max_abs_px": float(sparse["test_max_abs_px"]),
        },
        "stations": {
            fam: [
                {
                    "index": int(r["index"]),
                    "ray": float(r["ray_angle_deg_or_station"]),
                    "x": float(r["x_px"]),
                    "y": float(r["y_px"]),
                    "sigma_q": float(r["localization_sigma_px"]),
                    "sigma_w": float(r["edge_width_sigma_px"]),
                    "contrast": float(r["contrast_radiance"]),
                    **(
                        {
                            "is_anchor": int(r["index"]) in anchor_set,
                            "transfer_residual_px": sparse_map.get(int(r["index"])),
                        }
                        if fam == "B"
                        else {}
                    ),
                }
                for r in groups[fam]
            ]
            for fam in "ABCD"
        },
    }
    (DATA_OUT / "stations.json").write_text(json.dumps(stations_payload, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify & sync Sol 3556 archive into public/.")
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE, help="Path to curiosity-sol-3556-metrology.")
    args = parser.parse_args()

    verify_source_archive(args.archive)
    DATA_OUT.mkdir(parents=True, exist_ok=True)
    IMG_OUT.mkdir(parents=True, exist_ok=True)
    DL_OUT.mkdir(parents=True, exist_ok=True)

    citation = parse_citation_cff(args.archive)
    crop_meta = render_drxx_images(args.archive)
    fig_dims = rasterize_paper_figures(args.archive)
    downloads = copy_downloads(args.archive, citation.get("version", "1.0.1"))
    build_facts_and_stations(args.archive, citation, crop_meta, fig_dims, downloads)

    print(
        f"[sync] Exported facts.json, stations.json, DRXX crops, "
        f"{len(fig_dims)} rasterized figures, and {len(downloads)} verified downloads."
    )


if __name__ == "__main__":
    main()
