"""Verify README integrity, SVG validity, token freshness and Python syntax."""
from __future__ import annotations

import py_compile
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_design  # noqa: E402
from design_tokens import ROOT  # noqa: E402

README = ROOT / "README.md"
MARKERS = ("BENCH", "CAPTURE", "REPOS", "LANGS")
errors: list[str] = []


def check_markers(doc: str) -> None:
    for tag in MARKERS:
        start, end = f"<!-- {tag}:START -->", f"<!-- {tag}:END -->"
        if doc.count(start) != 1 or doc.count(end) != 1 or doc.index(start) > doc.index(end):
            errors.append(f"README markers for {tag} missing, duplicated or out of order")


def check_links(doc: str) -> None:
    headings = {re.sub(r"[^a-z0-9 -]", "", line.lstrip("#").lower()).replace(" ", "-")
                for line in doc.splitlines() if line.startswith("## ")}
    for anchor in re.findall(r"\]\(#([^)]+)\)", doc):
        if anchor not in headings:
            errors.append(f"Broken in-page anchor: #{anchor}")
    for src in re.findall(r'(?:src="|href=")(assets/[^"?#]+)', doc):
        if not (ROOT / src).exists():
            errors.append(f"Missing asset referenced in README: {src}")
    for link in re.findall(r"\]\((?!https?://|#|mailto:)([^)]+)\)", doc):
        if not (ROOT / link).exists():
            errors.append(f"Missing local link target: {link}")


def check_svgs() -> None:
    for path in sorted((ROOT / "assets").glob("*.svg")):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as exc:
            errors.append(f"Malformed SVG {path.relative_to(ROOT)}: {exc}")
            continue
        if not path.name.startswith("bench-trace"):
            if root.get("role") != "img":
                errors.append(f"Missing role=img in {path.name}")
            if root.find("{http://www.w3.org/2000/svg}title") is None:
                errors.append(f"Missing <title> in {path.name}")
            if root.find("{http://www.w3.org/2000/svg}desc") is None:
                errors.append(f"Missing <desc> in {path.name}")
        text = path.read_text(encoding="utf-8")
        if any(tok in text for tok in ("primitive.", "semantic.", "component.")):
            errors.append(f"Unresolved token path in {path.name}")


def check_python() -> None:
    for path in sorted((ROOT / "scripts").glob("*.py")):
        py_compile.compile(str(path), doraise=True)


def main() -> None:
    doc = README.read_text(encoding="utf-8")
    check_markers(doc)
    check_links(doc)
    check_svgs()
    check_python()

    # Ensure generated design-system artifacts match tokens.json
    build_design.CHECK_ONLY = True
    stale = build_design.main()
    for rel in stale:
        errors.append(f"Design system out of date: {rel}")

    if errors:
        print("Verification failed:")
        for err in errors:
            print("  - " + err)
        raise SystemExit(1)
    print("Verification passed: markers, links, SVGs, Python syntax and design tokens.")


if __name__ == "__main__":
    main()
