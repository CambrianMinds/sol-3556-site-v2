"""Verify that every `data-fact` element rendered in public/**/*.html matches public/data/facts.json,
and that every downloadable file matches public/downloads/SHA256SUMS.
"""

from __future__ import annotations

import hashlib
import json
import sys
from html.parser import HTMLParser
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = SITE_ROOT / "public"


class FactCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._stack: list[tuple[str, str, list[str]]] = []
        self.found: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if "data-fact" in attr_map and attr_map["data-fact"]:
            self._stack.append((tag, attr_map["data-fact"], []))

    def handle_data(self, data: str) -> None:
        if self._stack:
            self._stack[-1][2].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._stack and self._stack[-1][0] == tag:
            _, key, chunks = self._stack.pop()
            self.found.append((key, "".join(chunks).strip()))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    facts_data = json.loads((PUBLIC_DIR / "data" / "facts.json").read_text(encoding="utf-8"))
    facts: dict[str, str] = facts_data["facts"]

    errors: list[str] = []
    total_checked = 0
    html_files = sorted(PUBLIC_DIR.rglob("*.html"))
    for p in html_files:
        parser = FactCollector()
        parser.feed(p.read_text(encoding="utf-8"))
        for key, text in parser.found:
            total_checked += 1
            if key not in facts:
                errors.append(f"[UNKNOWN FACT] {p.relative_to(PUBLIC_DIR)}: {key}")
            elif text != facts[key]:
                errors.append(
                    f"[FACT MISMATCH] {p.relative_to(PUBLIC_DIR)} data-fact='{key}': "
                    f"rendered='{text}' != expected='{facts[key]}'"
                )

    # Verify downloads SHA256SUMS
    sums_path = PUBLIC_DIR / "downloads" / "SHA256SUMS"
    dl_checked = 0
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected_hash, fname = line.split("  ", 1)
        fp = PUBLIC_DIR / "downloads" / fname
        if not fp.is_file():
            errors.append(f"[MISSING DOWNLOAD] {fname}")
        elif sha256_file(fp) != expected_hash:
            errors.append(f"[DOWNLOAD HASH MISMATCH] {fname}")
        dl_checked += 1

    if errors:
        print("FACT CHECK FAILED:", *errors, sep="\n  ", file=sys.stderr)
        sys.exit(1)

    print(
        f"[check_facts] PASSED: {total_checked} rendered data-fact values across "
        f"{len(html_files)} pages and {dl_checked} downloads match facts.json & SHA256SUMS."
    )


if __name__ == "__main__":
    main()
