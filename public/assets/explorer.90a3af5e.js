/* Interactive Sol 3556 Metrology Explorer
   Draws all 111 measured stations, the exact 6-parameter M1 cylindrical model,
   and the 6-anchor withheld far-arc transfer directly in native DRXX pixel coordinates
   (viewBox = [x0 - 0.5, y0 - 0.5, width, height]). */

(() => {
  const svg = document.getElementById("explorer-svg");
  const img = document.getElementById("explorer-img");
  const readout = document.getElementById("station-readout");
  const m1List = document.getElementById("m1-params");
  if (!svg || !img) return;

  const SVG_NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs = {}) => {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    return node;
  };

  const ellipsePath = (cx, cy, a, b, thetaRad, steps = 160) => {
    const u = [Math.cos(thetaRad), Math.sin(thetaRad)];
    const n = [-u[1], u[0]];
    const parts = [];
    for (let i = 0; i <= steps; i++) {
      const psi = (i / steps) * Math.PI * 2;
      const x = cx + b * Math.cos(psi) * u[0] + a * Math.sin(psi) * n[0];
      const y = cy + b * Math.cos(psi) * u[1] + a * Math.sin(psi) * n[1];
      parts.push(`${i === 0 ? "M" : "L"}${x.toFixed(3)},${y.toFixed(3)}`);
    }
    return parts.join(" ") + " Z";
  };

  fetch("/data/stations.json")
    .then((r) => r.json())
    .then((data) => {
      const { crop, scale_mm_per_px: scale, m1_cylinder: m1, dorsal_locked_near_ellipse: near, far_transfer: tr, stations } = data;

      // Align SVG coordinate system exactly to pixel centers (x0..x1-1, y0..y1-1)
      svg.setAttribute("viewBox", `${crop.x0 - 0.5} ${crop.y0 - 0.5} ${crop.width_px} ${crop.height_px}`);

      // Populate live 6-parameter M1 table
      if (m1List) {
        const entries = [
          ["Near centre (x_c, y_c)", `(${m1.xc.toFixed(2)}, ${m1.yc.toFixed(2)}) px`],
          ["Semi-major a (diam)", `${m1.a.toFixed(2)} px (${(2 * m1.a * scale).toFixed(2)} mm)`],
          ["Semi-minor b (diam)", `${m1.b.toFixed(2)} px (${(2 * m1.b * scale).toFixed(2)} mm)`],
          ["Centre spacing L_proj", `${m1.L_proj.toFixed(2)} px (${(m1.L_proj * scale).toFixed(2)} mm)`],
          ["Axis angle θ", `${m1.theta_deg.toFixed(2)}°`],
          ["85-station joint RMS", `${m1.rms_px.toFixed(3)} px (${m1.rms_mm.toFixed(3)} mm)`],
        ];
        m1List.innerHTML = entries.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
      }

      const layers = {
        m1: el("g", { id: "layer-m1" }),
        transfer: el("g", { id: "layer-transfer" }),
        A: el("g", { id: "layer-A" }),
        B: el("g", { id: "layer-B" }),
        C: el("g", { id: "layer-C" }),
        D: el("g", { id: "layer-D" }),
      };
      for (const g of Object.values(layers)) svg.appendChild(g);

      // 1. Six-parameter M1 cylinder overlay
      const u = [Math.cos(m1.theta_rad), Math.sin(m1.theta_rad)];
      const n = [-u[1], u[0]];
      const crX = m1.xc - m1.L_proj * u[0];
      const crY = m1.yc - m1.L_proj * u[1];

      layers.m1.appendChild(el("path", { d: ellipsePath(m1.xc, m1.yc, m1.a, m1.b, m1.theta_rad), class: "m1-ellipse" }));
      layers.m1.appendChild(el("path", { d: ellipsePath(crX, crY, m1.a, m1.b, m1.theta_rad), class: "m1-ellipse" }));
      // Common upper tangent: c - a*n to cr - a*n
      layers.m1.appendChild(el("line", {
        x1: (crX - m1.a * n[0]).toFixed(3),
        y1: (crY - m1.a * n[1]).toFixed(3),
        x2: (m1.xc - m1.a * n[0]).toFixed(3),
        y2: (m1.yc - m1.a * n[1]).toFixed(3),
        class: "m1-tangent",
      }));
      // Shared axis line joining fitted centres
      layers.m1.appendChild(el("line", {
        x1: crX.toFixed(3),
        y1: crY.toFixed(3),
        x2: m1.xc.toFixed(3),
        y2: m1.yc.toFixed(3),
        class: "m1-axis",
      }));

      // 2. Withheld far-arc transfer (frozen dorsal-locked near ellipse translated to 6-anchor centre)
      const thNear = (near.theta_deg * Math.PI) / 180;
      const [trCx, trCy] = tr.center_xy;
      layers.transfer.appendChild(el("path", {
        d: ellipsePath(trCx, trCy, near.a, near.b, thNear),
        class: "transfer-ellipse",
      }));
      // Exaggerated residual stems (5x visual magnification so sub-pixel errors are legible)
      for (const pt of stations.B) {
        if (pt.transfer_residual_px == null) continue;
        const vx = pt.x - trCx;
        const vy = pt.y - trCy;
        const norm = Math.hypot(vx, vy) || 1;
        const mag = pt.transfer_residual_px * 5.0;
        layers.transfer.appendChild(el("line", {
          x1: pt.x.toFixed(3),
          y1: pt.y.toFixed(3),
          x2: (pt.x + (vx / norm) * mag).toFixed(3),
          y2: (pt.y + (vy / norm) * mag).toFixed(3),
          class: "residual-stem",
        }));
      }

      // 3. Stations A (circle), B (square; star/ring for anchors), C (triangle), D (cross)
      const showStation = (fam, pt) => {
        if (!readout) return;
        const extra = fam === "B"
          ? (pt.is_anchor
            ? " · 6-anchor positioning point"
            : ` · withheld residual: ${pt.transfer_residual_px >= 0 ? "+" : ""}${pt.transfer_residual_px.toFixed(4)} px (${(Math.abs(pt.transfer_residual_px) * scale).toFixed(3)} mm)`)
          : "";
        readout.textContent =
          `Family ${fam}[${pt.index}] · (${pt.x.toFixed(2)}, ${pt.y.toFixed(2)}) px · ` +
          `σ_q=${pt.sigma_q.toFixed(3)} px · ΔI=${pt.contrast.toFixed(4)} W m⁻² sr⁻¹ nm⁻¹${extra}`;
      };

      const bindInteractive = (node, fam, pt) => {
        node.classList.add("station-mark");
        node.setAttribute("tabindex", "0");
        node.setAttribute("role", "button");
        node.setAttribute("aria-label", `Family ${fam} station ${pt.index} at x ${pt.x.toFixed(1)}, y ${pt.y.toFixed(1)}`);
        node.addEventListener("pointerenter", () => showStation(fam, pt));
        node.addEventListener("focus", () => showStation(fam, pt));
        node.addEventListener("click", () => showStation(fam, pt));
      };

      for (const pt of stations.A) {
        const c = el("circle", { cx: pt.x.toFixed(3), cy: pt.y.toFixed(3), r: 0.62, fill: "#00b8d4" });
        bindInteractive(c, "A", pt);
        layers.A.appendChild(c);
      }

      for (const pt of stations.B) {
        const s = pt.is_anchor ? 1.45 : 1.05;
        const r = el("rect", {
          x: (pt.x - s / 2).toFixed(3),
          y: (pt.y - s / 2).toFixed(3),
          width: s,
          height: s,
          fill: pt.is_anchor ? "#ffffff" : "#f5b800",
          stroke: pt.is_anchor ? "#216b75" : "none",
          "stroke-width": pt.is_anchor ? 0.35 : 0,
        });
        bindInteractive(r, "B", pt);
        layers.B.appendChild(r);
      }

      for (const pt of stations.C) {
        const r = 0.78;
        const p = el("polygon", {
          points: `${pt.x.toFixed(3)},${(pt.y - r).toFixed(3)} ${(pt.x - r).toFixed(3)},${(pt.y + r).toFixed(3)} ${(pt.x + r).toFixed(3)},${(pt.y + r).toFixed(3)}`,
          fill: "#64dd17",
        });
        bindInteractive(p, "C", pt);
        layers.C.appendChild(p);
      }

      for (const pt of stations.D) {
        const r = 0.62;
        const g = el("path", {
          d: `M${(pt.x - r).toFixed(3)},${(pt.y - r).toFixed(3)} L${(pt.x + r).toFixed(3)},${(pt.y + r).toFixed(3)} M${(pt.x + r).toFixed(3)},${(pt.y - r).toFixed(3)} L${(pt.x - r).toFixed(3)},${(pt.y + r).toFixed(3)}`,
          stroke: "#ff5252",
          "stroke-width": 0.38,
        });
        bindInteractive(g, "D", pt);
        layers.D.appendChild(g);
      }

      // Wire layer checkboxes
      for (const [key, layerEl] of Object.entries(layers)) {
        const cb = document.querySelector(`input[data-layer="${key}"]`);
        if (!cb) continue;
        const sync = () => {
          layerEl.style.display = cb.checked ? "" : "none";
        };
        cb.addEventListener("change", sync);
        sync();
      }

      // Wire RGB vs Luminance backdrop switch
      const lumToggle = document.getElementById("toggle-lum");
      if (lumToggle) {
        lumToggle.addEventListener("change", () => {
          img.src = lumToggle.checked ? "/img/drxx-lum-8x.webp" : "/img/drxx-crop-8x.webp";
        });
      }
    })
    .catch(() => {
      if (readout) readout.textContent = "Unable to load station coordinate overlay.";
    });
})();
