/* Progressive enhancement: responsive navbar ResizeObserver, two-state theme toggle, copy buttons.
   Site remains 100% readable and navigable without JavaScript. */

(() => {
  // 1. Popover polyfill (loaded only if native Popover API is missing)
  if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
    import("https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js").catch(() => {});
  }

  // 2. Responsive single-tree navigation (modern-web-guidance `navbar`)
  const header = document.querySelector(".site-header");
  const inner = header?.querySelector(".header-inner");
  const menu = document.getElementById("site-menu");

  if (header && inner && menu) {
    let lastWidth = 0;

    const syncNavLayout = (force = false) => {
      const w = header.getBoundingClientRect().width;
      const isCurrentlyWide = header.classList.contains("is-wide");
      if (!force && !isCurrentlyWide && w <= lastWidth) {
        lastWidth = w;
        return;
      }
      lastWidth = w;

      const wasOpen = !isCurrentlyWide && menu.matches(":popover-open");
      header.classList.add("is-measuring");
      header.classList.add("is-wide");
      menu.removeAttribute("popover");

      const fits = inner.scrollWidth <= inner.clientWidth + 1;
      if (!fits) {
        header.classList.remove("is-wide");
        menu.setAttribute("popover", "auto");
        if (wasOpen && typeof menu.showPopover === "function") {
          try {
            menu.showPopover();
          } catch {
            // ignore if top-layer unavailable
          }
        }
      }

      requestAnimationFrame(() => header.classList.remove("is-measuring"));
    };

    const ro = new ResizeObserver(() => syncNavLayout(false));
    ro.observe(header);
    ro.observe(menu);
    syncNavLayout(true);
  }

  // 3. Two-state dark mode toggle (modern-web-guidance `dark-mode-toggle`)
  const metaScheme = document.querySelector('meta[name="color-scheme"]');
  const toggleBtn = document.getElementById("theme-toggle");
  const mqlDark = window.matchMedia("(prefers-color-scheme: dark)");

  const getStored = () => {
    try {
      return localStorage.getItem("color-scheme");
    } catch {
      return null;
    }
  };

  const applyScheme = (val) => {
    if (metaScheme) {
      metaScheme.content = val || "light dark";
    }
  };

  if (toggleBtn && metaScheme) {
    toggleBtn.addEventListener("click", () => {
      const sys = mqlDark.matches ? "dark" : "light";
      const stored = getStored();
      const current = stored || sys;
      const target = current === "dark" ? "light" : "dark";

      try {
        if (target === sys) {
          localStorage.removeItem("color-scheme");
          applyScheme(null);
        } else {
          localStorage.setItem("color-scheme", target);
          applyScheme(target);
        }
      } catch {
        applyScheme(target);
      }
    });

    window.addEventListener("storage", (ev) => {
      if (ev.key === "color-scheme") {
        applyScheme(ev.newValue);
      }
    });
  }

  // 4. Copy-to-clipboard buttons for reproduction commands
  for (const btn of document.querySelectorAll(".copy-btn[data-copy-target]")) {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent.trim());
        const prev = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(() => {
          btn.textContent = prev;
        }, 1600);
      } catch {
        btn.textContent = "Select text";
      }
    });
  }
})();
