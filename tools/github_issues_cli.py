#!/usr/bin/env python3
"""Local GitHub Issues CLI wrapper. Supports DEMO_MODE and live `gh` CLI."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import (
    ROOT,
    emit_json,
    is_demo_mode,
    load_demo_json,
    record_evidence,
    run_cli,
    save_demo_json,
)


def _repo_args(repo_override: str | None) -> list[str]:
    repo = (repo_override or os.getenv("GITHUB_REPO", "")).strip()
    return ["--repo", repo] if repo else []


def _run_gh(args: list[str]) -> str:
    try:
        proc = subprocess.run(
            ["gh", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("GitHub CLI ('gh') is not installed or not found in PATH.") from exc
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "gh command failed").strip()[:500]
        raise RuntimeError(f"gh error (exit {proc.returncode}): {msg}")
    return proc.stdout


def cmd_get(args):
    if is_demo_mode():
        db = load_demo_json("github_issues.json")
        issue = db["issues"].get(str(args.number))
        if not issue:
            emit_json({"error": f"GitHub Issue #{args.number} not found in demo_data"})
            sys.exit(1)
        compact = {
            "number": issue["number"],
            "title": issue["title"],
            "state": issue["state"],
            "labels": issue.get("labels", []),
            "url": issue.get("url"),
            "body": (issue.get("body") or "")[:1500],
        }
    else:
        raw_text = _run_gh(
            [
                "issue",
                "view",
                str(args.number),
                *_repo_args(args.repo),
                "--json",
                "number,title,state,labels,url,body",
            ]
        )
        try:
            raw = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Invalid JSON returned by gh CLI: {exc}") from exc
        if not isinstance(raw, dict):
            raise RuntimeError(f"Unexpected JSON payload returned by gh CLI: expected object, got {type(raw).__name__}")
        compact = {
            "number": raw.get("number"),
            "title": raw.get("title"),
            "state": raw.get("state"),
            "labels": [lbl.get("name") for lbl in raw.get("labels") or [] if isinstance(lbl, dict)],
            "url": raw.get("url"),
            "body": (raw.get("body") or "")[:1500],
        }

    record_evidence(
        "github_issue_read",
        "PASS",
        "github_issues_cli",
        f"Fetched GitHub Issue #{compact['number']}",
        details={"issue": compact["number"], "url": compact.get("url")},
    )
    emit_json(compact)


def cmd_create(args):
    labels = [lbl.strip() for lbl in args.labels.split(",") if lbl.strip()] if args.labels else []
    if is_demo_mode():
        db = load_demo_json("github_issues.json")
        next_num = max([int(k) for k in db["issues"].keys()] + [142]) + 1
        url = f"https://github.com/dajoen/agentic-engineering-/issues/{next_num}"
        db["issues"][str(next_num)] = {
            "number": next_num,
            "title": args.title,
            "state": "OPEN",
            "labels": labels,
            "url": url,
            "body": args.body,
            "comments": [],
        }
        save_demo_json("github_issues.json", db)
        result = {"created": next_num, "title": args.title, "url": url, "mode": "demo"}
    else:
        gh_args = ["issue", "create", *_repo_args(args.repo), "--title", args.title, "--body", args.body]
        for lbl in labels:
            gh_args.extend(["--label", lbl])
        url = _run_gh(gh_args).strip().splitlines()[-1].strip()
        num_str = url.rstrip("/").rsplit("/", 1)[-1]
        issue_num = int(num_str) if num_str.isdigit() else num_str
        result = {"created": issue_num, "title": args.title, "url": url, "mode": "live"}

    record_evidence(
        "github_issue_created",
        "PASS",
        "github_issues_cli",
        f"Created GitHub Issue #{result['created']}",
        details={"issue": result["created"], "url": result.get("url")},
    )
    emit_json(result)


def cmd_comment(args):
    if is_demo_mode():
        db = load_demo_json("github_issues.json")
        issue = db["issues"].get(str(args.number))
        if not issue:
            emit_json({"error": f"GitHub Issue #{args.number} not found in demo_data"})
            sys.exit(1)
        issue.setdefault("comments", []).append(args.message)
        save_demo_json("github_issues.json", db)
        result = {
            "number": int(args.number),
            "comment_added": True,
            "comment_preview": args.message[:140],
            "mode": "demo",
        }
    else:
        out = _run_gh(
            [
                "issue",
                "comment",
                str(args.number),
                *_repo_args(args.repo),
                "--body",
                args.message,
            ]
        ).strip()
        result = {
            "number": int(args.number),
            "comment_added": True,
            "comment_url": out.splitlines()[-1].strip() if out else None,
            "comment_preview": args.message[:140],
            "mode": "live",
        }

    record_evidence(
        "github_issue_commented",
        "PASS",
        "github_issues_cli",
        f"Posted evidence comment on GitHub Issue #{args.number}",
        details={"issue": int(args.number), "comment_url": result.get("comment_url")},
    )
    emit_json(result)


def main():
    parser = argparse.ArgumentParser(description="Local GitHub Issues CLI")
    parser.add_argument("--repo", default=None, help="Optional: owner/repo override")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_get = sub.add_parser("get")
    p_get.add_argument("number", type=int)
    p_get.set_defaults(func=cmd_get)

    p_create = sub.add_parser("create")
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--body", required=True)
    p_create.add_argument("--labels", default="")
    p_create.set_defaults(func=cmd_create)

    p_comment = sub.add_parser("comment")
    p_comment.add_argument("number", type=int)
    p_comment.add_argument("--message", required=True)
    p_comment.set_defaults(func=cmd_comment)

    args = parser.parse_args()
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
