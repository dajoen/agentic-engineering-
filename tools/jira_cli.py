#!/usr/bin/env python3
"""Lokale Jira CLI-wrapper (geen MCP vereist). Ondersteunt DEMO_MODE en live Jira REST API."""
import argparse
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


def _jira_auth() -> tuple[str, str, str | None]:
    base = require_env("JIRA_BASE_URL").rstrip("/")
    token = require_env("JIRA_API_TOKEN")
    user = os.getenv("JIRA_USER_EMAIL", "").strip() or None
    return base, token, user


def cmd_get(args):
    if is_demo_mode():
        db = load_demo_json("jira_issues.json")
        issue = db["issues"].get(args.key)
        if not issue:
            emit_json({"error": f"Ticket {args.key} niet gevonden"})
            sys.exit(1)
        compact = {
            "key": issue["key"],
            "summary": issue["summary"],
            "status": issue["status"],
            "priority": issue["priority"],
            "description": issue["description"],
            "acceptance_criteria": issue["acceptance_criteria"],
            "confluence_ref": issue.get("confluence_ref"),
        }
    else:
        base, token, user = _jira_auth()
        key_q = urllib.parse.quote(args.key, safe="")
        raw = http_json(f"{base}/rest/api/2/issue/{key_q}", token, username=user)
        fields = raw.get("fields") or {}
        compact = {
            "key": raw.get("key"),
            "summary": fields.get("summary"),
            "status": (fields.get("status") or {}).get("name"),
            "priority": (fields.get("priority") or {}).get("name"),
            "description": (fields.get("description") or "")[:1500],
        }

    record_evidence("jira_story_read", "PASS", "jira_cli", f"Jira ticket {args.key} opgehaald")
    emit_json(compact)


def cmd_create(args):
    criteria = [c.strip() for c in args.criteria.split(";") if c.strip()] if args.criteria else []
    if is_demo_mode():
        db = load_demo_json("jira_issues.json")
        next_num = max([int(k.split("-")[1]) for k in db["issues"].keys()] + [140]) + 1
        key = f"DEVOPS-{next_num}"
        db["issues"][key] = {
            "key": key,
            "summary": args.summary,
            "status": "To Do",
            "priority": args.priority,
            "description": args.description,
            "acceptance_criteria": criteria,
            "comments": [],
        }
        save_demo_json("jira_issues.json", db)
        result = {"created": key, "summary": args.summary, "status": "To Do", "priority": args.priority}
    else:
        base, token, user = _jira_auth()
        description = args.description
        if criteria:
            bullet_list = "\n".join(f"- {item}" for item in criteria)
            description = f"{description}\n\nAcceptatiecriteria:\n{bullet_list}"
        fields = {
            "project": {"key": os.getenv("JIRA_PROJECT_KEY", "DEVOPS")},
            "summary": args.summary,
            "description": description,
            "issuetype": {"name": "Story"},
        }
        if args.priority:
            fields["priority"] = {"name": args.priority}
        raw = http_json(
            f"{base}/rest/api/2/issue",
            token,
            method="POST",
            payload={"fields": fields},
            username=user,
        )
        result = {"created": raw.get("key"), "summary": args.summary, "priority": args.priority}

    record_evidence("jira_story_created", "PASS", "jira_cli", f"Story aangemaakt: {result['created']}")
    emit_json(result)


def cmd_comment(args):
    if is_demo_mode():
        db = load_demo_json("jira_issues.json")
        issue = db["issues"].get(args.key)
        if not issue:
            emit_json({"error": f"Ticket {args.key} niet gevonden"})
            sys.exit(1)
        issue.setdefault("comments", []).append(args.message)
        save_demo_json("jira_issues.json", db)
        result = {"key": args.key, "comment_added": True, "comment_preview": args.message[:120]}
    else:
        base, token, user = _jira_auth()
        key_q = urllib.parse.quote(args.key, safe="")
        http_json(
            f"{base}/rest/api/2/issue/{key_q}/comment",
            token,
            method="POST",
            payload={"body": args.message},
            username=user,
        )
        result = {"key": args.key, "comment_added": True}

    record_evidence("jira_comment_posted", "PASS", "jira_cli", f"Bewijs-comment geplaatst op {args.key}")
    emit_json(result)


def cmd_transition(args):
    if is_demo_mode():
        db = load_demo_json("jira_issues.json")
        issue = db["issues"].get(args.key)
        if not issue:
            emit_json({"error": f"Ticket {args.key} niet gevonden"})
            sys.exit(1)
        old = issue["status"]
        issue["status"] = args.status
        save_demo_json("jira_issues.json", db)
        result = {"key": args.key, "from": old, "to": args.status}
    else:
        base, token, user = _jira_auth()
        key_q = urllib.parse.quote(args.key, safe="")
        transitions_resp = http_json(f"{base}/rest/api/2/issue/{key_q}/transitions", token, username=user)
        transitions = transitions_resp.get("transitions") or []
        wanted = args.status.strip().lower()
        match = next(
            (
                t
                for t in transitions
                if (t.get("name") or "").strip().lower() == wanted
                or ((t.get("to") or {}).get("name") or "").strip().lower() == wanted
            ),
            None,
        )
        if not match:
            available = [t.get("name") for t in transitions if t.get("name")]
            raise RuntimeError(
                f"Transitie naar '{args.status}' niet gevonden voor {args.key}. Beschikbaar: {available}"
            )
        http_json(
            f"{base}/rest/api/2/issue/{key_q}/transitions",
            token,
            method="POST",
            payload={"transition": {"id": match["id"]}},
            username=user,
        )
        result = {"key": args.key, "transition_id": match["id"], "to": args.status}

    emit_json(result)


def main():
    parser = argparse.ArgumentParser(description="Lokale Jira CLI (No-MCP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_get = sub.add_parser("get")
    p_get.add_argument("key")
    p_get.set_defaults(func=cmd_get)

    p_create = sub.add_parser("create")
    p_create.add_argument("--summary", required=True)
    p_create.add_argument("--description", required=True)
    p_create.add_argument("--criteria", default="")
    p_create.add_argument("--priority", default="Medium")
    p_create.set_defaults(func=cmd_create)

    p_comment = sub.add_parser("comment")
    p_comment.add_argument("key")
    p_comment.add_argument("--message", required=True)
    p_comment.set_defaults(func=cmd_comment)

    p_tr = sub.add_parser("transition")
    p_tr.add_argument("key")
    p_tr.add_argument("--status", required=True)
    p_tr.set_defaults(func=cmd_transition)

    args = parser.parse_args()
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
