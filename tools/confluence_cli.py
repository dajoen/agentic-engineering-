#!/usr/bin/env python3
"""Lokale Confluence CLI-wrapper voor runbooks & ADR's."""
import argparse
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import emit_json, http_json, is_demo_mode, load_demo_json, record_evidence, save_demo_json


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
        base = os.environ["CONFLUENCE_BASE_URL"].rstrip("/")
        cql = urllib.parse.quote(f'text ~ "{args.query}"')
        raw = http_json(f"{base}/rest/api/content/search?cql={cql}&limit=10", os.environ["CONFLUENCE_API_TOKEN"])
        matches = [
            {
                "id": p.get("id"),
                "title": p.get("title"),
                "space": p.get("space", {}).get("key"),
            }
            for p in raw.get("results", [])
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
        base = os.environ["CONFLUENCE_BASE_URL"].rstrip("/")
        raw = http_json(
            f"{base}/rest/api/content/{args.page_id}?expand=body.storage,space,version",
            os.environ["CONFLUENCE_API_TOKEN"],
        )
        page = {
            "id": raw.get("id"),
            "space": raw.get("space", {}).get("key"),
            "title": raw.get("title"),
            "content": raw.get("body", {}).get("storage", {}).get("value", "")[:1500],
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
        base = os.environ["CONFLUENCE_BASE_URL"].rstrip("/")
        token = os.environ["CONFLUENCE_API_TOKEN"]
        raw = http_json(f"{base}/rest/api/content/{args.page_id}?expand=body.storage,version", token)
        version = raw.get("version", {}).get("number", 1) + 1
        existing_body = raw.get("body", {}).get("storage", {}).get("value", "")
        payload = {
            "id": args.page_id,
            "type": raw.get("type", "page"),
            "title": raw.get("title", ""),
            "version": {"number": version},
            "body": {"storage": {"value": f"{existing_body}<p>Update: {args.note}</p>", "representation": "storage"}},
        }
        http_json(f"{base}/rest/api/content/{args.page_id}", token, method="PUT", payload=payload)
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
    args.func(args)


if __name__ == "__main__":
    main()
