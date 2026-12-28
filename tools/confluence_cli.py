#!/usr/bin/env python3
"""Lokale Confluence CLI-wrapper voor runbooks & ADR's."""
import argparse
import html
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import (
    emit_json,
    http_json,
    is_demo_mode,
    load_demo_json,
    record_evidence,
    require_env,
    run_cli,
    save_demo_json,
)


def _confluence_auth() -> tuple[str, str, str | None]:
    base = require_env("CONFLUENCE_BASE_URL").rstrip("/")
    token = require_env("CONFLUENCE_API_TOKEN")
    user = os.getenv("CONFLUENCE_USER_EMAIL", "").strip() or None
    return base, token, user


def _escape_cql_term(query: str) -> str:
    return query.replace("\\", "\\\\").replace('"', '\\"')


def cmd_search(args):
    if is_demo_mode():
        db = load_demo_json("confluence_pages.json")
        q = args.query.lower()
        matches = [
            {"id": p["id"], "title": p["title"], "space": p["space"], "summary": p["summary"]}
            for p in db["pages"].values()
            if q in p["title"].lower() or q in p["content"].lower() or q in p["summary"].lower()
        ]
    else:
        base, token, user = _confluence_auth()
        cql = urllib.parse.quote(f'text ~ "{_escape_cql_term(args.query)}"')
        raw = http_json(f"{base}/rest/api/content/search?cql={cql}&limit=10", token, username=user)
        matches = [
            {
                "id": p.get("id"),
                "title": p.get("title"),
                "space": (p.get("space") or {}).get("key"),
            }
            for p in raw.get("results") or []
        ]
    record_evidence(
        "confluence_checked",
        "PASS",
        "confluence_cli",
        f"Confluence gezocht op '{args.query}' ({len(matches)} hits)",
    )
    emit_json({"query": args.query, "hits": matches})


def cmd_get(args):
    if is_demo_mode():
        db = load_demo_json("confluence_pages.json")
        page = db["pages"].get(args.page_id)
        if not page:
            emit_json({"error": f"Pagina {args.page_id} niet gevonden"})
            sys.exit(1)
    else:
        base, token, user = _confluence_auth()
        page_q = urllib.parse.quote(args.page_id, safe="")
        raw = http_json(
            f"{base}/rest/api/content/{page_q}?expand=body.storage,space,version",
            token,
            username=user,
        )
        storage = ((raw.get("body") or {}).get("storage") or {})
        page = {
            "id": raw.get("id"),
            "space": (raw.get("space") or {}).get("key"),
            "title": raw.get("title"),
            "content": (storage.get("value") or "")[:1500],
        }
    record_evidence("confluence_checked", "PASS", "confluence_cli", f"Confluence pagina {args.page_id} gelezen")
    emit_json(page)


def cmd_update(args):
    if is_demo_mode():
        db = load_demo_json("confluence_pages.json")
        page = db["pages"].get(args.page_id)
        if not page:
            emit_json({"error": f"Pagina {args.page_id} niet gevonden"})
            sys.exit(1)
        page["content"] = page["content"] + f"\n- Update: {args.note}"
        save_demo_json("confluence_pages.json", db)
        result = {"updated": args.page_id, "note": args.note, "mode": "demo"}
    else:
        base, token, user = _confluence_auth()
        page_q = urllib.parse.quote(args.page_id, safe="")
        raw = http_json(
            f"{base}/rest/api/content/{page_q}?expand=body.storage,space,version",
            token,
            username=user,
        )
        version = ((raw.get("version") or {}).get("number") or 1) + 1
        existing_body = (((raw.get("body") or {}).get("storage") or {}).get("value") or "")
        safe_note = html.escape(args.note, quote=True)
        payload = {
            "id": args.page_id,
            "type": raw.get("type", "page"),
            "title": raw.get("title", ""),
            "version": {"number": version},
            "body": {
                "storage": {
                    "value": f"{existing_body}<p>Update: {safe_note}</p>",
                    "representation": "storage",
                }
            },
        }
        space_key = (raw.get("space") or {}).get("key")
        if space_key:
            payload["space"] = {"key": space_key}
        http_json(f"{base}/rest/api/content/{page_q}", token, method="PUT", payload=payload, username=user)
        result = {"updated": args.page_id, "note": args.note, "mode": "live", "version": version}
    record_evidence("confluence_checked", "PASS", "confluence_cli", f"Confluence pagina {args.page_id} bijgewerkt")
    emit_json(result)


def main():
    parser = argparse.ArgumentParser(description="Lokale Confluence CLI (No-MCP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_s = sub.add_parser("search")
    p_s.add_argument("--query", required=True)
    p_s.set_defaults(func=cmd_search)

    p_g = sub.add_parser("get")
    p_g.add_argument("--page-id", required=True)
    p_g.set_defaults(func=cmd_get)

    p_u = sub.add_parser("update")
    p_u.add_argument("--page-id", required=True)
    p_u.add_argument("--note", required=True)
    p_u.set_defaults(func=cmd_update)

    args = parser.parse_args()
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
