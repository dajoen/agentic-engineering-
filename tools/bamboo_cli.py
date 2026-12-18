#!/usr/bin/env python3
"""Lokale Bamboo CLI-wrapper met tokenzuinige logfiltering."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.common import emit_json, http_json, is_demo_mode, load_demo_json, record_evidence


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
        base = os.environ["BAMBOO_BASE_URL"].rstrip("/")
        raw = http_json(f"{base}/rest/api/latest/result/{args.plan}/latest.json", os.environ["BAMBOO_API_TOKEN"])
        result = {
            "plan": args.plan,
            "latest_build": raw.get("buildResultKey"),
            "state": raw.get("buildState"),
            "duration_sec": raw.get("buildDurationInSeconds"),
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
        filtered = [l for l in lines if any(k in l.upper() for k in ("ERROR", "FAIL", "ASSERT", "EXCEPTION"))]
        selected = filtered[:15] if args.errors_only else lines[-30:]
        result = {
            "build": args.build,
            "raw_lines_count": len(lines),
            "returned_lines_count": len(selected),
            "lines": selected,
        }
    else:
        result = {"build": args.build, "note": "Configureer live log endpoint op basis van jouw Bamboo versie."}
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
        base = os.environ["BAMBOO_BASE_URL"].rstrip("/")
        raw = http_json(
            f"{base}/rest/api/latest/queue/{args.plan}.json",
            os.environ["BAMBOO_API_TOKEN"],
            method="POST",
        )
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
    args.func(args)


if __name__ == "__main__":
    main()
