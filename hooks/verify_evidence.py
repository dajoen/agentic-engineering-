#!/usr/bin/env python3
"""
Evidence Policy Gate (Stop Hook)
Controleert of alle vereiste bewijsstukken voor het opgegeven taaktype
aanwezig, recent, succesvol (PASS) én geldig voor de huidige workspace-state
zijn in .evidence/evidence_log.jsonl.

Exit codes:
  0 -> PASS (agent mag stoppen / push toegestaan)
  2 -> BLOCKED (ontbrekend, verouderd of gefaald bewijs -> agent moet werk afmaken)
  1 -> Configuratie- of aanroepfout
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.common import compute_workspace_fingerprint  # noqa: E402

POLICY_PATH = ROOT / "policies" / "evidence-policy.yaml"
EVIDENCE_LOG = ROOT / ".evidence" / "evidence_log.jsonl"
DEFAULT_CODE_BOUND_EVIDENCE = ["lint_passed", "tests_passed", "k8s_manifest_validated"]


def _strip_yaml_comment(raw_line: str) -> str:
    """Verwijdert YAML-commentaar (#) zonder '#' binnen quotes weg te knippen."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(raw_line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw_line[idx - 1].isspace():
                return raw_line[:idx].rstrip()
    return raw_line.rstrip()


def _unquote(value: str) -> str:
    val = value.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def parse_simple_policy_yaml(path: Path) -> dict:
    """Zero-dependency parser voor policies/evidence-policy.yaml met sectie-validatie."""
    data = {
        "max_age_minutes": 60,
        "code_bound_evidence": None,
        "task_policies": {},
    }
    section = None
    current_task = None
    in_required = False

    for lineno, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = _strip_yaml_comment(raw_line)
        if not line.strip():
            continue
        if "\t" in line[: len(line) - len(line.lstrip())]:
            raise ValueError(f"Ongeldige tab-indentatie in {path}:{lineno}")

        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0:
            current_task = None
            in_required = False
            if stripped.startswith("max_age_minutes:"):
                raw_age = stripped.split(":", 1)[1].strip()
                try:
                    age = int(raw_age)
                except ValueError as exc:
                    raise ValueError(f"max_age_minutes moet een geheel getal zijn ({path}:{lineno})") from exc
                if age <= 0:
                    raise ValueError(f"max_age_minutes moet > 0 zijn ({path}:{lineno})")
                data["max_age_minutes"] = age
                section = None
            elif stripped == "task_policies:":
                section = "task_policies"
            elif stripped == "code_bound_evidence:":
                section = "code_bound_evidence"
                data["code_bound_evidence"] = []
            elif stripped.startswith("version:"):
                section = None
            else:
                raise ValueError(f"Onbekende top-level sleutel '{stripped}' ({path}:{lineno})")
        elif section == "code_bound_evidence":
            if stripped.startswith("- "):
                data["code_bound_evidence"].append(_unquote(stripped[2:]))
            else:
                raise ValueError(f"Lijstitem verwacht onder code_bound_evidence ({path}:{lineno})")
        elif section == "task_policies":
            if indent == 2 and stripped.endswith(":"):
                current_task = stripped[:-1].strip()
                data["task_policies"][current_task] = {"description": "", "required_evidence": []}
                in_required = False
            elif current_task and indent == 4:
                if stripped.startswith("description:"):
                    data["task_policies"][current_task]["description"] = _unquote(stripped.split(":", 1)[1])
                    in_required = False
                elif stripped == "required_evidence:":
                    in_required = True
                else:
                    raise ValueError(f"Onbekend veld '{stripped}' in taak '{current_task}' ({path}:{lineno})")
            elif current_task and in_required and indent >= 6 and stripped.startswith("- "):
                data["task_policies"][current_task]["required_evidence"].append(_unquote(stripped[2:]))
            else:
                raise ValueError(f"Onverwachte YAML-structuur op regel {lineno}: {stripped}")
        else:
            raise ValueError(f"Onverwachte geneste regel buiten sectie op regel {lineno}: {stripped}")

    if data["code_bound_evidence"] is None:
        data["code_bound_evidence"] = list(DEFAULT_CODE_BOUND_EVIDENCE)
    if not data["task_policies"]:
        raise ValueError(f"Geen task_policies gevonden in {path}")

    return data


def load_recent_evidence(max_age_minutes: int, evidence_log: Path = EVIDENCE_LOG) -> dict:
    """Laadt het meest recente bewijs per evidence_type binnen het tijdvenster."""
    latest = {}
    if not evidence_log.exists():
        return latest

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)
    for line in evidence_log.read_text(encoding="utf-8").splitlines():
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


def verify(
    task_type: str,
    policy_path: Path = POLICY_PATH,
    evidence_log: Path = EVIDENCE_LOG,
    workspace_fingerprint: str | None = None,
) -> tuple[int, dict]:
    if not policy_path.exists():
        return 1, {"status": "ERROR", "message": f"Policy niet gevonden: {policy_path}"}

    try:
        policy = parse_simple_policy_yaml(policy_path)
    except ValueError as exc:
        return 1, {"status": "ERROR", "message": f"Ongeldige policy YAML: {exc}"}

    task_cfg = policy["task_policies"].get(task_type)
    if not task_cfg:
        return 1, {
            "status": "ERROR",
            "message": f"Onbekend taaktype '{task_type}'. Kies uit: {list(policy['task_policies'].keys())}",
        }

    current_fp = workspace_fingerprint if workspace_fingerprint is not None else compute_workspace_fingerprint()
    code_bound = set(policy.get("code_bound_evidence", DEFAULT_CODE_BOUND_EVIDENCE))
    recent = load_recent_evidence(policy["max_age_minutes"], evidence_log=evidence_log)
    required = task_cfg["required_evidence"]

    passed = []
    missing = []
    failed = []
    stale = []

    for req in required:
        item = recent.get(req)
        if not item:
            missing.append(req)
        elif item.get("status") != "PASS":
            failed.append(
                {
                    "evidence_type": req,
                    "tool": item.get("tool", ""),
                    "summary": item.get("summary", ""),
                    "details": item.get("details", {}),
                }
            )
        elif req in code_bound and item.get("workspace_fingerprint") != current_fp:
            stale.append(
                {
                    "evidence_type": req,
                    "recorded_fingerprint": item.get("workspace_fingerprint"),
                    "current_fingerprint": current_fp,
                    "reason": "Code, tests of manifests zijn gewijzigd sinds dit bewijs werd vastgelegd.",
                }
            )
        else:
            passed.append(
                {
                    "evidence_type": req,
                    "timestamp": item["timestamp"],
                    "tool": item.get("tool", ""),
                    "summary": item.get("summary", ""),
                    "workspace_fingerprint": item.get("workspace_fingerprint"),
                }
            )

    if missing or failed or stale:
        return 2, {
            "status": "BLOCKED",
            "task_type": task_type,
            "workspace_fingerprint": current_fp,
            "reason": "Policy gate weigert afronding: niet alle verplichte bewijsstukken zijn actueel en groen.",
            "passed_count": len(passed),
            "required_count": len(required),
            "missing_evidence": missing,
            "failed_evidence": failed,
            "stale_evidence": stale,
            "next_action": (
                "Voer de ontbrekende of verouderde lokale tools/skills opnieuw uit "
                "en draai verify_evidence.py opnieuw."
            ),
        }

    return 0, {
        "status": "PASS",
        "task_type": task_type,
        "workspace_fingerprint": current_fp,
        "message": "Alle verplichte bewijsstukken zijn aanwezig, actueel en gevalideerd. Afronding toegestaan.",
        "passed_count": len(passed),
        "required_count": len(required),
        "evidence": passed,
    }


def format_markdown_summary(code: int, report: dict) -> str:
    """Genereert een compacte Markdown-samenvatting (bijv. voor GitHub Actions Step Summary)."""
    status = report.get("status", "UNKNOWN")
    icon = "✅" if code == 0 else ("🚫" if code == 2 else "❌")
    lines = [
        f"## {icon} Evidence Policy Gate — `{status}`",
        "",
        f"- **Task type:** `{report.get('task_type', 'unknown')}`",
        f"- **Workspace fingerprint:** `{report.get('workspace_fingerprint', 'n/a')}`",
        f"- **Checks passed:** `{report.get('passed_count', 0)} / {report.get('required_count', 0)}`",
        "",
    ]

    evidence = report.get("evidence") or []
    if evidence:
        lines.extend(
            [
                "| Evidence Type | Status | Tool | Summary | Timestamp (UTC) |",
                "| :--- | :---: | :--- | :--- | :--- |",
            ]
        )
        for item in evidence:
            summary = str(item.get("summary", "")).replace("|", "\\|")
            lines.append(
                f"| `{item['evidence_type']}` | ✅ PASS | `{item.get('tool', '')}` "
                f"| {summary} | `{item.get('timestamp', '')}` |"
            )
        lines.append("")

    missing = report.get("missing_evidence") or []
    if missing:
        lines.append("### Missing Evidence")
        lines.extend(f"- `{item}`" for item in missing)
        lines.append("")

    failed = report.get("failed_evidence") or []
    if failed:
        lines.append("### Failed Evidence")
        for item in failed:
            lines.append(f"- `{item['evidence_type']}` (`{item.get('tool', '')}`): {item.get('summary', '')}")
        lines.append("")

    stale = report.get("stale_evidence") or []
    if stale:
        lines.append("### Stale Evidence (Workspace Changed)")
        for item in stale:
            lines.append(
                f"- `{item['evidence_type']}`: recorded `{item.get('recorded_fingerprint')}` "
                f"!= current `{item.get('current_fingerprint')}`"
            )
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Verify DevOps evidence policy before stopping.")
    parser.add_argument(
        "--task-type",
        default="story_execution",
        help="Taaktype uit policies/evidence-policy.yaml (default: story_execution)",
    )
    parser.add_argument(
        "--github-summary",
        action="store_true",
        help="Schrijf Markdown-samenvatting naar $GITHUB_STEP_SUMMARY (indien aanwezig)",
    )
    parser.add_argument(
        "--summary-file",
        default=None,
        help="Optioneel bestandspad om de Markdown-samenvatting naar weg te schrijven",
    )
    args = parser.parse_args()
    code, report = verify(args.task_type)
    print(json.dumps(report, indent=2, ensure_ascii=False))

    summary_target = args.summary_file
    if not summary_target and args.github_summary:
        summary_target = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_target:
        md = format_markdown_summary(code, report)
        with Path(summary_target).open("a", encoding="utf-8") as fh:
            fh.write(md + "\n")

    sys.exit(code)


if __name__ == "__main__":
    main()
