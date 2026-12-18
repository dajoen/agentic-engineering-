#!/usr/bin/env python3
"""
Evidence Policy Gate (Stop Hook)
Controleert of alle vereiste bewijsstukken voor het opgegeven taaktype
aanwezig, recent en succesvol (PASS) zijn in .evidence/evidence_log.jsonl.

Exit codes:
  0 -> PASS (agent mag stoppen / push toegestaan)
  2 -> BLOCKED (ontbrekend of gefaald bewijs -> agent moet eerst werk afmaken)
  1 -> Configuratie- of aanroepfout
"""
import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = ROOT / "policies" / "evidence-policy.yaml"
EVIDENCE_LOG = ROOT / ".evidence" / "evidence_log.jsonl"


def parse_simple_policy_yaml(path: Path) -> dict:
    """Zero-dependency parser voor policies/evidence-policy.yaml."""
    data = {"max_age_minutes": 60, "task_policies": {}}
    current_task = None
    in_required = False

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0 and stripped.startswith("max_age_minutes:"):
            data["max_age_minutes"] = int(stripped.split(":", 1)[1].strip())
        elif indent == 2 and stripped.endswith(":"):
            current_task = stripped[:-1].strip()
            data["task_policies"][current_task] = {"description": "", "required_evidence": []}
            in_required = False
        elif current_task and indent == 4:
            if stripped.startswith("description:"):
                data["task_policies"][current_task]["description"] = (
                    stripped.split(":", 1)[1].strip().strip('"').strip("'")
                )
                in_required = False
            elif stripped.startswith("required_evidence:"):
                in_required = True
        elif current_task and in_required and stripped.startswith("- "):
            data["task_policies"][current_task]["required_evidence"].append(stripped[2:].strip())

    return data


def load_recent_evidence(max_age_minutes: int) -> dict:
    """Laadt het meest recente bewijs per evidence_type binnen het tijdvenster."""
    latest = {}
    if not EVIDENCE_LOG.exists():
        return latest

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)
    for line in EVIDENCE_LOG.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            ts = datetime.fromisoformat(entry["timestamp"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= cutoff:
                latest[entry["evidence_type"]] = entry
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            continue
    return latest


def verify(task_type: str) -> tuple[int, dict]:
    if not POLICY_PATH.exists():
        return 1, {"status": "ERROR", "message": f"Policy niet gevonden: {POLICY_PATH}"}

    policy = parse_simple_policy_yaml(POLICY_PATH)
    task_cfg = policy["task_policies"].get(task_type)
    if not task_cfg:
        return 1, {
            "status": "ERROR",
            "message": f"Onbekend taaktype '{task_type}'. Kies uit: {list(policy['task_policies'].keys())}",
        }

    recent = load_recent_evidence(policy["max_age_minutes"])
    required = task_cfg["required_evidence"]

    passed = []
    missing = []
    failed = []

    for req in required:
        item = recent.get(req)
        if not item:
            missing.append(req)
        elif item.get("status") != "PASS":
            failed.append({"evidence_type": req, "details": item.get("details", "")})
        else:
            passed.append({
                "evidence_type": req,
                "timestamp": item["timestamp"],
                "tool": item.get("tool", ""),
                "summary": item.get("summary", ""),
            })

    if missing or failed:
        return 2, {
            "status": "BLOCKED",
            "task_type": task_type,
            "reason": "Policy gate weigert afronding: niet alle verplichte bewijsstukken zijn groen.",
            "passed_count": len(passed),
            "required_count": len(required),
            "missing_evidence": missing,
            "failed_evidence": failed,
            "next_action": "Voer de ontbrekende lokale tools/skills uit en draai verify_evidence.py opnieuw.",
        }

    return 0, {
        "status": "PASS",
        "task_type": task_type,
        "message": "Alle verplichte bewijsstukken zijn aanwezig en gevalideerd. Afronding toegestaan.",
        "passed_count": len(passed),
        "required_count": len(required),
        "evidence": passed,
    }


def main():
    parser = argparse.ArgumentParser(description="Verify DevOps evidence policy before stopping.")
    parser.add_argument(
        "--task-type",
        default="story_execution",
        help="Taaktype uit policies/evidence-policy.yaml (default: story_execution)",
    )
    args = parser.parse_args()
    code, report = verify(args.task_type)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(code)


if __name__ == "__main__":
    main()
