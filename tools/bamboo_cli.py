#!/usr/bin/env python3
"""Lokale Bamboo CLI-wrapper met tokenzuinige logfiltering."""
import argparse
import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import (
    emit_json,
    http_json,
    http_request,
    is_demo_mode,
    load_demo_json,
    record_evidence,
    require_env,
    run_cli,
)

ERROR_KEYWORDS = ("ERROR", "FAIL", "ASSERT", "EXCEPTION")


def _filter_log_lines(lines: list[str], errors_only: bool) -> list[str]:
    if errors_only:
        return [line for line in lines if any(k in line.upper() for k in ERROR_KEYWORDS)][:15]
    return lines[-30:]


def _extract_bamboo_log_lines(raw_text: str) -> list[str]:
    """Ondersteunt zowel Bamboo JSON logEntries als plain-text buildlogs."""
    stripped = raw_text.strip()
    if stripped.startswith("{"):
        try:
            parsed = json.loads(stripped)
            entries = (parsed.get("logEntries") or {}).get("logEntry") or []
            return [e.get("unstyledLog") or e.get("log") or "" for e in entries if isinstance(e, dict)]
        except json.JSONDecodeError:
            pass
    return raw_text.splitlines()


def cmd_status(args):
    if is_demo_mode():
        db = load_demo_json("bamboo_builds.json")
        plan = db["plans"].get(args.plan)
        if not plan:
            emit_json({"error": f"Bamboo plan {args.plan} niet gevonden"})
            sys.exit(1)
        result = {
            "plan": args.plan,
            "latest_build": plan["latest_build"],
            "state": plan["state"],
            "duration_sec": plan["duration_sec"],
            "branch": plan["branch"],
            "failed_stage": plan.get("failed_stage"),
        }
    else:
        base = require_env("BAMBOO_BASE_URL").rstrip("/")
        token = require_env("BAMBOO_API_TOKEN")
        plan_q = urllib.parse.quote(args.plan, safe="")
        raw = http_json(f"{base}/rest/api/latest/result/{plan_q}/latest.json?expand=stages", token)
        stages = ((raw.get("stages") or {}).get("stage") or [])
        failed_stage = next((s.get("name") for s in stages if s.get("state") == "Failed"), None)
        result = {
            "plan": args.plan,
            "latest_build": raw.get("buildResultKey"),
            "state": raw.get("buildState"),
            "duration_sec": raw.get("buildDurationInSeconds"),
            "branch": (raw.get("plan") or {}).get("shortName"),
            "failed_stage": failed_stage,
        }

    status = "PASS" if result.get("state") in ("Successful", "PASS") else "FAIL"
    record_evidence(
        "bamboo_status_checked",
        status,
        "bamboo_cli",
        f"Bamboo {args.plan}: {result.get('state')}",
        details={
            "plan": args.plan,
            "latest_build": result.get("latest_build"),
            "state": result.get("state"),
            "failed_stage": result.get("failed_stage"),
        },
    )
    emit_json(result)
    sys.exit(0 if status == "PASS" else 1)


def cmd_logs(args):
    if is_demo_mode():
        db = load_demo_json("bamboo_builds.json")
        if args.build not in db["build_logs"]:
            emit_json({"error": f"Bamboo build logs voor {args.build} niet gevonden"})
            sys.exit(1)
        lines = db["build_logs"][args.build]
    else:
        base = require_env("BAMBOO_BASE_URL").rstrip("/")
        token = require_env("BAMBOO_API_TOKEN")
        build_q = urllib.parse.quote(args.build, safe="")
        template = os.getenv(
            "BAMBOO_LOG_URL_TEMPLATE",
            "{base}/rest/api/latest/result/{build}.json?expand=logEntries",
        )
        url = template.format(base=base, build=build_q)
        raw_text = http_request(url, token, accept="application/json, text/plain;q=0.9")
        lines = _extract_bamboo_log_lines(raw_text)

    selected = _filter_log_lines(lines, errors_only=args.errors_only)
    result = {
        "build": args.build,
        "raw_lines_count": len(lines),
        "returned_lines_count": len(selected),
        "lines": selected,
    }
    emit_json(result)


def cmd_trigger(args):
    if is_demo_mode():
        result = {
            "plan": args.plan,
            "triggered": True,
            "mode": "demo",
            "queued_build": f"{args.plan}-89",
            "note": "Controleer de uiteindelijke buildstatus met 'bamboo_cli.py status' voor evidence.",
        }
    else:
        base = require_env("BAMBOO_BASE_URL").rstrip("/")
        token = require_env("BAMBOO_API_TOKEN")
        plan_q = urllib.parse.quote(args.plan, safe="")
        raw = http_json(f"{base}/rest/api/latest/queue/{plan_q}.json", token, method="POST")
        result = {
            "plan": args.plan,
            "triggered": True,
            "mode": "live",
            "queued_build": raw.get("buildResultKey"),
        }
    emit_json(result)


def main():
    parser = argparse.ArgumentParser(description="Lokale Bamboo CLI (No-MCP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status")
    p_st.add_argument("--plan", required=True)
    p_st.set_defaults(func=cmd_status)

    p_lg = sub.add_parser("logs")
    p_lg.add_argument("--build", required=True)
    p_lg.add_argument("--errors-only", action="store_true")
    p_lg.set_defaults(func=cmd_logs)

    p_tr = sub.add_parser("trigger")
    p_tr.add_argument("--plan", required=True)
    p_tr.set_defaults(func=cmd_trigger)

    args = parser.parse_args()
    run_cli(args.func, args)


if __name__ == "__main__":
    main()
