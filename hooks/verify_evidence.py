#!/usr/bin/env python3
"""
Evidence Policy Gate (Stop Hook)
Verifies that all required evidence entries for the specified task type
are present, fresh, successful (PASS), and valid for the current workspace state
in .evidence/evidence_log.jsonl.

Exit codes:
  0 -> PASS (agent may stop / push allowed)
  2 -> BLOCKED (missing, failed, or stale evidence -> agent must finish work first)
  1 -> Configuration or invocation error
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.common import _FINGERPRINT_DIRS, compute_workspace_fingerprint  # noqa: E402

POLICY_PATH = ROOT / "policies" / "evidence-policy.yaml"
EVIDENCE_LOG = ROOT / ".evidence" / "evidence_log.jsonl"
DEFAULT_CODE_BOUND_EVIDENCE = ["lint_passed", "tests_passed", "k8s_manifest_validated"]


def _strip_yaml_comment(raw_line: str) -> str:
    """Strip YAML comments (#) without removing '#' inside quoted strings."""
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
    """Zero-dependency parser for policies/evidence-policy.yaml with section validation."""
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
            raise ValueError(f"Invalid tab indentation in {path}:{lineno}")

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
                    raise ValueError(f"max_age_minutes must be an integer ({path}:{lineno})") from exc
                if age <= 0:
                    raise ValueError(f"max_age_minutes must be > 0 ({path}:{lineno})")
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
                raise ValueError(f"Unknown top-level key '{stripped}' ({path}:{lineno})")
        elif section == "code_bound_evidence":
            if stripped.startswith("- "):
                data["code_bound_evidence"].append(_unquote(stripped[2:]))
            else:
                raise ValueError(f"Expected list item under code_bound_evidence ({path}:{lineno})")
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
                    raise ValueError(f"Unknown field '{stripped}' in task '{current_task}' ({path}:{lineno})")
            elif current_task and in_required and indent >= 6 and stripped.startswith("- "):
                data["task_policies"][current_task]["required_evidence"].append(_unquote(stripped[2:]))
            else:
                raise ValueError(f"Unexpected YAML structure on line {lineno}: {stripped}")
        else:
            raise ValueError(f"Unexpected nested line outside a section on line {lineno}: {stripped}")

    if data["code_bound_evidence"] is None:
        data["code_bound_evidence"] = list(DEFAULT_CODE_BOUND_EVIDENCE)
    if not data["task_policies"]:
        raise ValueError(f"No task_policies found in {path}")

    return data


def load_recent_evidence(max_age_minutes: int, evidence_log: Path = EVIDENCE_LOG) -> dict:
    """Load the most recent evidence entry per evidence_type within the time window."""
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
        return 1, {"status": "ERROR", "message": f"Policy file not found: {policy_path}"}

    try:
        policy = parse_simple_policy_yaml(policy_path)
    except ValueError as exc:
        return 1, {"status": "ERROR", "message": f"Invalid policy YAML: {exc}"}

    task_cfg = policy["task_policies"].get(task_type)
    if not task_cfg:
        return 1, {
            "status": "ERROR",
            "message": f"Unknown task type '{task_type}'. Choose from: {list(policy['task_policies'].keys())}",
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
                    "reason": "Code, tests, or manifests changed since this evidence was recorded.",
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
            "reason": "Policy gate refuses completion: not all required evidence entries are fresh and green.",
            "passed_count": len(passed),
            "required_count": len(required),
            "missing_evidence": missing,
            "failed_evidence": failed,
            "stale_evidence": stale,
            "next_action": (
                "Re-run the missing, failed, or stale local tools/skills "
                "and execute verify_evidence.py again."
            ),
        }

    return 0, {
        "status": "PASS",
        "task_type": task_type,
        "workspace_fingerprint": current_fp,
        "message": "All required evidence entries are present, fresh, and verified. Completion allowed.",
        "passed_count": len(passed),
        "required_count": len(required),
        "evidence": passed,
    }


def format_markdown_summary(code: int, report: dict) -> str:
    """Generate a compact Markdown summary (e.g. for GitHub Actions Step Summary)."""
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


def has_dirty_code_changes(root: Path = ROOT) -> bool:
    """Return True if tracked/untracked code or manifest files have uncommitted changes."""
    if not (root / ".git").exists():
        return True
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return True
    if proc.returncode != 0:
        return True

    for raw_line in proc.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        rel = raw_line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip()
        rel = rel.strip('"')
        top_part = rel.split("/", 1)[0]
        if top_part in _FINGERPRINT_DIRS:
            return True
        if "/" not in rel and rel.endswith(".py"):
            return True
    return False


def format_stop_reason(report: dict) -> str:
    """Build a concise, actionable stop-block reason for AI agent Stop hooks."""
    parts = []
    missing = report.get("missing_evidence") or []
    failed = report.get("failed_evidence") or []
    stale = report.get("stale_evidence") or []
    if missing:
        parts.append("missing: " + ", ".join(missing))
    if failed:
        parts.append("failed: " + ", ".join(item["evidence_type"] for item in failed))
    if stale:
        parts.append("stale (workspace changed): " + ", ".join(item["evidence_type"] for item in stale))
    detail = "; ".join(parts) if parts else "required evidence is incomplete"
    task_type = report.get("task_type", "code_review")
    return (
        f"Evidence Policy Gate BLOCKED ({task_type}): {detail}. "
        f"Run the required checks in tools/ and verify with "
        f"`python3 hooks/verify_evidence.py --task-type {task_type}` before stopping."
    )


def evaluate_hook_response(
    hook_format: str,
    task_type: str,
    hook_input: dict | None = None,
    *,
    policy_path: Path = POLICY_PATH,
    evidence_log: Path = EVIDENCE_LOG,
    workspace_fingerprint: str | None = None,
    only_when_dirty: bool = False,
    task_env_set: bool = False,
    dirty_checker=None,
) -> tuple[int, dict, str]:
    """
    Evaluate the evidence gate and format output for raw CLI, Claude Code, or Antigravity hooks.
    Returns (exit_code, stdout_payload, stderr_message).
    """
    payload_in = hook_input if isinstance(hook_input, dict) else {}
    if hook_format == "antigravity":
        term_reason = payload_in.get("terminationReason", "")
        if term_reason and term_reason != "NO_TOOL_CALL":
            return 0, {}, ""

    if only_when_dirty and not task_env_set:
        check_dirty = dirty_checker if dirty_checker is not None else has_dirty_code_changes
        if not check_dirty():
            if hook_format == "raw":
                return 0, {"status": "SKIPPED", "task_type": task_type, "reason": "No code or manifest changes."}, ""
            return 0, {}, ""

    code, report = verify(
        task_type,
        policy_path=policy_path,
        evidence_log=evidence_log,
        workspace_fingerprint=workspace_fingerprint,
    )

    if hook_format == "antigravity":
        if code == 0:
            return 0, {}, ""
        if code == 2:
            return 0, {"decision": "continue", "reason": format_stop_reason(report)}, ""
        return 0, {}, report.get("message", "Evidence gate configuration error.")

    if hook_format == "claude":
        if code == 0:
            return 0, {}, ""
        if code == 2:
            reason = format_stop_reason(report)
            return 2, {"decision": "block", "reason": reason}, reason
        return 1, report, report.get("message", "")

    return code, report, ""


def _read_stdin_json() -> dict:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    try:
        raw = sys.stdin.read().strip()
        if not raw:
            return {}
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def main():
    parser = argparse.ArgumentParser(description="Verify DevOps evidence policy before stopping.")
    parser.add_argument(
        "--task-type",
        default="story_execution",
        help="Task type from policies/evidence-policy.yaml (default: story_execution)",
    )
    parser.add_argument(
        "--hook-format",
        choices=("raw", "claude", "antigravity"),
        default="raw",
        help="Output/exit-code contract for agent Stop hooks (default: raw)",
    )
    parser.add_argument(
        "--only-when-dirty",
        action="store_true",
        help="Skip enforcement when AGENT_TASK_TYPE is unset and no code/manifest files changed",
    )
    parser.add_argument(
        "--github-summary",
        action="store_true",
        help="Append Markdown summary to $GITHUB_STEP_SUMMARY (when set)",
    )
    parser.add_argument(
        "--summary-file",
        default=None,
        help="Optional file path to write the Markdown summary to",
    )
    args = parser.parse_args()

    hook_input = _read_stdin_json() if args.hook_format != "raw" else {}
    task_env_set = bool(os.getenv("AGENT_TASK_TYPE", "").strip())
    code, report, stderr_msg = evaluate_hook_response(
        args.hook_format,
        args.task_type,
        hook_input=hook_input,
        only_when_dirty=args.only_when_dirty,
        task_env_set=task_env_set,
    )

    if stderr_msg:
        print(stderr_msg, file=sys.stderr)
    print(json.dumps(report, indent=2, ensure_ascii=False))

    summary_target = args.summary_file
    if not summary_target and args.github_summary:
        summary_target = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_target and args.hook_format == "raw":
        md = format_markdown_summary(code, report)
        with Path(summary_target).open("a", encoding="utf-8") as fh:
            fh.write(md + "\n")

    sys.exit(code)


if __name__ == "__main__":
    main()
