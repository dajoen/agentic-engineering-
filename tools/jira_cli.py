#!/usr/bin/env python3
"""Lokale Jira CLI-wrapper (geen MCP vereist). Ondersteunt DEMO_MODE en live Jira REST API."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import emit_json, http_json, is_demo_mode, load_demo_json, record_evidence, save_demo_json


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
        base = os.environ["JIRA_BASE_URL"].rstrip("/")
        raw = http_json(f"{base}/rest/api/2/issue/{args.key}", os.environ["JIRA_API_TOKEN"])
        fields = raw.get("fields", {})
        compact = {
            "key": raw.get("key"),
            "summary": fields.get("summary"),
            "status": fields.get("status", {}).get("name"),
            "priority": fields.get("priority", {}).get("name"),
            "description": fields.get("description", "")[:1500],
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
        result = {"created": key, "summary": args.summary, "status": "To Do"}
    else:
        base = os.environ["JIRA_BASE_URL"].rstrip("/")
        payload = {
            "fields": {
                "project": {"key": os.getenv("JIRA_PROJECT_KEY", "DEVOPS")},
                "summary": args.summary,
                "description": args.description,
                "issuetype": {"name": "Story"},
            }
        }
        raw = http_json(f"{base}/rest/api/2/issue", os.environ["JIRA_API_TOKEN"], method="POST", payload=payload)
        result = {"created": raw.get("key"), "summary": args.summary}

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
        base = os.environ["JIRA_BASE_URL"].rstrip("/")
        http_json(
            f"{base}/rest/api/2/issue/{args.key}/comment",
            os.environ["JIRA_API_TOKEN"],
            method="POST",
            payload={"body": args.message},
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
        result = {"key": args.key, "requested_status": args.status, "note": "Map transitionId per Jira workflow"}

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
    args.func(args)


if __name__ == "__main__":
    main()
