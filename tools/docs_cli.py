#!/usr/bin/env python3
"""Lokale Git Docs & ADR CLI-wrapper (GitHub-native alternatief voor Confluence, geen MCP)."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import ROOT, emit_json, record_evidence, run_cli

DOCS_DIR = ROOT / "docs"


def _doc_files() -> list[Path]:
    if not DOCS_DIR.exists():
        return []
    return sorted(p for p in DOCS_DIR.rglob("*.md") if p.is_file())


def _extract_title(content: str, fallback: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def _extract_id(path: Path) -> str:
    stem = path.stem
    parts = stem.split("-")
    if len(parts) >= 2 and parts[0].upper() == "ADR" and parts[1].isdigit():
        return f"ADR-{parts[1]}"
    return stem


def cmd_search(args):
    q = args.query.lower()
    hits = []
    for path in _doc_files():
        content = path.read_text(encoding="utf-8")
        title = _extract_title(content, path.stem)
        if q in title.lower() or q in content.lower() or q in path.name.lower():
            hits.append(
                {
                    "id": _extract_id(path),
                    "file": path.relative_to(ROOT).as_posix(),
                    "title": title,
                }
            )
    record_evidence(
        "docs_adr_checked",
        "PASS",
        "docs_cli",
        f"Git docs gezocht op '{args.query}' ({len(hits)} hit(s))",
        details={"query": args.query, "hits": len(hits)},
    )
    emit_json({"query": args.query, "hits": hits})


def cmd_get(args):
    match = None
    if args.file:
        candidate = ROOT / args.file if not Path(args.file).is_absolute() else Path(args.file)
        if candidate.is_file():
            match = candidate
    elif args.id:
        wanted = args.id.strip().lower()
        for path in _doc_files():
            if _extract_id(path).lower() == wanted or path.stem.lower().startswith(wanted):
                match = path
                break

    if not match:
        target = args.id or args.file
        emit_json({"error": f"Document/ADR '{target}' niet gevonden onder docs/"})
        sys.exit(1)

    content = match.read_text(encoding="utf-8")
    rel = match.relative_to(ROOT).as_posix()
    doc_id = _extract_id(match)
    result = {
        "id": doc_id,
        "file": rel,
        "title": _extract_title(content, match.stem),
        "content": content[:1500],
    }
    record_evidence(
        "docs_adr_checked",
        "PASS",
        "docs_cli",
        f"ADR/document {doc_id} gelezen ({rel})",
        details={"id": doc_id, "file": rel},
    )
    emit_json(result)


def main():
    parser = argparse.ArgumentParser(description="Lokale Git Docs & ADR CLI (No-MCP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_s = sub.add_parser("search")
    p_s.add_argument("--query", required=True)
    p_s.set_defaults(func=cmd_search)

    p_g = sub.add_parser("get")
    p_g.add_argument("--id", default=None, help="Bijv. ADR-301")
    p_g.add_argument("--file", default=None, help="Relatief pad, bijv. docs/adr/ADR-301-k8s-probes-security.md")
    p_g.set_defaults(func=cmd_get)

    args = parser.parse_args()
    if args.cmd == "get" and not args.id and not args.file:
        parser.error("Geef --id of --file op bij 'get'")
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
