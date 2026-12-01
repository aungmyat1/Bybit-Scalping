"""Check the documentation tree: broken relative links and orphan documents.

Usage:
    python scripts/check_docs.py            # exit 1 on any problem
    python scripts/check_docs.py --orphans  # also fail on unreachable docs

A document is reachable if README.md or docs/README.md links to it, directly or
through other documents. Links inside fenced code blocks are ignored. External
(http, https, mailto) links and in-page anchors are not checked.

Read-only: this script never writes a file.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ENTRY_POINTS = (ROOT / "README.md", DOCS / "README.md")
# Generated evidence is allowed to sit outside the link graph: it is reached
# through the evidence index, and nothing links to every dated run.
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"^\s*(```|~~~)")


def _links(path: Path) -> list[str]:
    found: list[str] = []
    in_fence = False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        found.extend(LINK.findall(line))
    return found


def _resolve(source: Path, target: str) -> Path | None:
    if target.startswith(("http://", "https://", "mailto:", "#")):
        return None
    target = unquote(target.split("#", 1)[0])
    if not target:
        return None
    return (source.parent / target).resolve()


def markdown_files() -> list[Path]:
    files = [p for p in DOCS.rglob("*.md")]
    files.append(ROOT / "README.md")
    return sorted(p.resolve() for p in files if p.exists())


def check() -> tuple[list[str], list[Path]]:
    broken: list[str] = []
    graph: dict[Path, set[Path]] = {}
    for md in markdown_files():
        graph[md] = set()
        for target in _links(md):
            resolved = _resolve(md, target)
            if resolved is None:
                continue
            if not resolved.exists():
                broken.append(f"{md.relative_to(ROOT)}: {target}")
                continue
            graph[md].add(resolved)
    seen: set[Path] = set()
    stack = [p.resolve() for p in ENTRY_POINTS if p.exists()]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node, ()))
    orphans = [p for p in graph if p not in seen]
    return broken, orphans


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--orphans", action="store_true",
                        help="treat unreachable documents as failures")
    args = parser.parse_args(argv)
    broken, orphans = check()
    for item in broken:
        print(f"BROKEN  {item}")
    for item in orphans:
        print(f"ORPHAN  {item.relative_to(ROOT)}")
    print(f"{len(broken)} broken link(s), {len(orphans)} orphan document(s)")
    if broken or (args.orphans and orphans):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
