#!/usr/bin/env python3
"""Lokale GitHub Actions CLI-wrapper met tokenzuinige logfiltering (geen MCP vereist)."""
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
)

ERROR_KEYWORDS = ("ERROR", "FAIL", "ASSERT", "EXCEPTION", "BLOCKED")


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
        raise RuntimeError("GitHub CLI ('gh') is niet geïnstalleerd of niet aanwezig in PATH.") from exc
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "gh opdracht gefaald").strip()[:500]
        raise RuntimeError(f"gh fout (exit {proc.returncode}): {msg}")
    return proc.stdout


def _filter_log_lines(lines: list[str], errors_only: bool) -> list[str]:
    if errors_only:
        return [line for line in lines if any(k in line.upper() for k in ERROR_KEYWORDS)][:15]
    return lines[-30:]


def cmd_status(args):
    if is_demo_mode():
        db = load_demo_json("github_actions.json")
        runs = db.get("runs", [])
        if args.branch:
            matching = [r for r in runs if r.get("branch") == args.branch]
            run = matching[0] if matching else (runs[0] if runs else None)
        else:
            run = runs[0] if runs else None
        if not run:
            emit_json({"error": "Geen GitHub Actions runs gevonden in demo_data"})
            sys.exit(1)
        result = {
            "run_id": run["run_id"],
            "workflow": run["workflow"],
            "branch": run["branch"],
            "status": run["status"],
            "conclusion": run["conclusion"],
            "url": run["url"],
        }
    else:
        gh_args = [
            "run",
            "list",
            *_repo_args(args.repo),
            "--limit",
            "1",
            "--json",
            "databaseId,workflowName,headBranch,status,conclusion,url",
        ]
        if args.branch:
            gh_args.extend(["--branch", args.branch])
        if args.workflow:
            gh_args.extend(["--workflow", args.workflow])
        raw_list = json.loads(_run_gh(gh_args))
        if not raw_list:
            emit_json({"error": f"Geen GitHub Actions runs gevonden (branch={args.branch or 'any'})"})
            sys.exit(1)
        latest = raw_list[0]
        result = {
            "run_id": latest.get("databaseId"),
            "workflow": latest.get("workflowName"),
            "branch": latest.get("headBranch"),
            "status": latest.get("status"),
            "conclusion": latest.get("conclusion"),
            "url": latest.get("url"),
        }

    ev_status = "PASS" if result.get("conclusion") == "success" else "FAIL"
    record_evidence(
        "github_actions_checked",
        ev_status,
        "github_actions_cli",
        f"GitHub Actions run {result['run_id']} ({result.get('branch')}): {result.get('conclusion')}",
        details={
            "run_id": result.get("run_id"),
            "branch": result.get("branch"),
            "conclusion": result.get("conclusion"),
            "url": result.get("url"),
        },
    )
    emit_json(result)
    sys.exit(0 if ev_status == "PASS" else 1)


def cmd_logs(args):
    if is_demo_mode():
        db = load_demo_json("github_actions.json")
        run_key = str(args.run_id)
        if run_key not in db.get("run_logs", {}):
            emit_json({"error": f"Geen demo logs gevonden voor GitHub Actions run {args.run_id}"})
            sys.exit(1)
        lines = db["run_logs"][run_key]
    else:
        flag = "--log-failed" if args.errors_only else "--log"
        raw_text = _run_gh(["run", "view", str(args.run_id), *_repo_args(args.repo), flag])
        lines = raw_text.splitlines()

    selected = _filter_log_lines(lines, errors_only=args.errors_only)
    emit_json(
        {
            "run_id": args.run_id,
            "raw_lines_count": len(lines),
            "returned_lines_count": len(selected),
            "lines": selected,
        }
    )


def cmd_trigger(args):
    if is_demo_mode():
        result = {
            "workflow": args.workflow,
            "branch": args.branch or "main",
            "triggered": True,
            "mode": "demo",
            "note": "Controleer de uiteindelijke runstatus met 'github_actions_cli.py status' voor evidence.",
        }
    else:
        gh_args = ["workflow", "run", args.workflow, *_repo_args(args.repo)]
        if args.branch:
            gh_args.extend(["--ref", args.branch])
        _run_gh(gh_args)
        result = {
            "workflow": args.workflow,
            "branch": args.branch or "default",
            "triggered": True,
            "mode": "live",
        }
    emit_json(result)


def main():
    parser = argparse.ArgumentParser(description="Lokale GitHub Actions CLI (No-MCP)")
    parser.add_argument("--repo", default=None, help="Optioneel: owner/repo override")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status")
    p_st.add_argument("--branch", default=None)
    p_st.add_argument("--workflow", default=None)
    p_st.set_defaults(func=cmd_status)

    p_lg = sub.add_parser("logs")
    p_lg.add_argument("--run-id", required=True, type=int)
    p_lg.add_argument("--errors-only", action="store_true")
    p_lg.set_defaults(func=cmd_logs)

    p_tr = sub.add_parser("trigger")
    p_tr.add_argument("--workflow", default="ci.yml")
    p_tr.add_argument("--branch", default=None)
    p_tr.set_defaults(func=cmd_trigger)

    args = parser.parse_args()
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
