"""Audit internal links, images, alt attributes, dimensions, and external URLs in public/."""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = SITE_ROOT / "public"


class LinkAndImgParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.srcs: list[str] = []
        self.imgs: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        am = dict(attrs)
        if tag in ("a", "link") and am.get("href"):
            self.links.append(am["href"] or "")
        if tag in ("script", "img", "source") and am.get("src"):
            self.srcs.append(am["src"] or "")
        if tag == "img":
            self.imgs.append(am)


def resolve_internal(href: str, page_path: Path) -> Path | None:
    clean = href.split("#", 1)[0].split("?", 1)[0]
    if not clean:
        return page_path
    if clean.startswith("/"):
        target = PUBLIC_DIR / clean.lstrip("/")
    else:
        target = page_path.parent / clean
    if target.is_dir():
        target = target / "index.html"
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit public/ HTML links, images, and external URLs.")
    parser.add_argument("--skip-http", action="store_true", help="Skip live HTTP checks.")
    args = parser.parse_args()

    errors: list[str] = []
    ext_urls: set[str] = set()
    html_files = sorted(PUBLIC_DIR.rglob("*.html"))

    for p in html_files:
        rel = p.relative_to(PUBLIC_DIR).as_posix()
        hp = LinkAndImgParser()
        hp.feed(p.read_text(encoding="utf-8"))

        for href in hp.links:
            if href.startswith(("http://", "https://")):
                ext_urls.add(href)
                continue
            if href.startswith(("mailto:", "tel:", "#")):
                continue
            target = resolve_internal(href, p)
            if target is None or not target.exists():
                errors.append(f"[BROKEN LINK] {rel} -> {href}")

        for src in hp.srcs:
            if src.startswith(("http://", "https://", "data:")):
                continue
            target = resolve_internal(src, p)
            if target is None or not target.exists():
                errors.append(f"[MISSING ASSET] {rel} -> {src}")

        for img in hp.imgs:
            if not (img.get("alt") or "").strip():
                errors.append(f"[EMPTY ALT] {rel}: {img.get('src')}")
            if not img.get("width") or not img.get("height"):
                errors.append(f"[MISSING IMG DIMS] {rel}: {img.get('src')}")

    if not args.skip_http:
        headers = {"User-Agent": "Mozilla/5.0 (Sol3556-SiteAuditor/1.0)"}
        for u in sorted(ext_urls):
            req = urllib.request.Request(u, headers=headers, method="HEAD")
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    code = resp.status
            except urllib.error.HTTPError as e:
                code = e.code
            except urllib.error.URLError as exc:
                if "pds-geosciences.wustl.edu" in u and "CERTIFICATE_VERIFY_FAILED" in str(exc):
                    continue
                errors.append(f"[URL ERROR] {u}: {exc}")
                continue
            if code >= 400 and not (code == 403 and ("doi.org/10.1002/" in u or "people.com" in u)):
                errors.append(f"[HTTP {code}] {u}")

    if errors:
        print("LINK AUDIT FAILED:", *errors, sep="\n  ", file=sys.stderr)
        sys.exit(1)

    print(
        f"[check_links] PASSED: {len(html_files)} pages checked, "
        f"0 broken links/assets/alts ({len(ext_urls)} external URLs cataloged)."
    )


if __name__ == "__main__":
    main()
