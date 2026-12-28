#!/usr/bin/env python3
"""
GitHub-Native Live Stage Demo for the Agentic DevOps Framework (MCP-compatible & Local CLI).
Works in both modes:
  - 100% offline: python3 demo_runner_github.py                  (DEMO_MODE=true)
  - Live GitHub:  python3 demo_runner_github.py --live --issue 2 (via `gh` CLI)

Demonstrates in 3 clear steps:
  1. Policy Gate BLOCKS when an agent stops without evidence (exit 2)
  2. GitHub Issues + local ADR + Quality/K8s + GitHub Actions collect deterministic evidence
  3. Policy Gate PASSES (exit 0) with a workspace-bound evidence trail
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from tools.common import clear_demo_state, clear_evidence, compute_workspace_fingerprint

ROOT = Path(__file__).resolve().parent

USE_COLOR = not os.getenv("NO_COLOR")
YELLOW = "\033[1;33m" if USE_COLOR else ""
GREEN = "\033[1;32m" if USE_COLOR else ""
RED = "\033[1;31m" if USE_COLOR else ""
CYAN = "\033[1;36m" if USE_COLOR else ""
DIM = "\033[2m" if USE_COLOR else ""
RESET = "\033[0m" if USE_COLOR else ""


def banner(title: str):
    print(f"\n{YELLOW}{'=' * 74}")
    print(f"  {title}")
    print(f"{'=' * 74}{RESET}")


def run_step(label: str, cmd: list[str], env: dict[str, str], expect_fail: bool = False) -> int:
    print(f"\n{CYAN}▶ {label}{RESET}")
    print(f"{DIM}  $ {' '.join(cmd)}{RESET}")
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.stderr.strip():
        print(proc.stderr.strip())
    if expect_fail:
        if proc.returncode != 0:
            status_txt = f"{RED}BLOCKED as expected (exit {proc.returncode}){RESET}"
        else:
            status_txt = f"{RED}ERROR: unexpected PASS when block was expected (exit 0){RESET}"
    elif proc.returncode == 0:
        status_txt = f"{GREEN}OK (exit 0){RESET}"
    else:
        status_txt = f"{RED}ERROR (exit {proc.returncode}){RESET}"
    print(f"  Status: {status_txt}")
    return proc.returncode


def _current_branch() -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except OSError:
        pass
    return "main"


def main():
    parser = argparse.ArgumentParser(description="GitHub-native Agentic DevOps Demo (offline or live)")
    parser.add_argument("--live", action="store_true", help="Talk live to GitHub via 'gh' CLI (DEMO_MODE=false)")
    parser.add_argument("--issue", type=int, default=142, help="GitHub Issue number (default: 142 in demo mode)")
    parser.add_argument("--branch", default=None, help="Branch to check GitHub Actions status on")
    parser.add_argument("--repo", default=None, help="Optional: owner/repo override for live mode")
    args = parser.parse_args()

    env = os.environ.copy()
    if args.live:
        env["DEMO_MODE"] = "false"
    else:
        env.setdefault("DEMO_MODE", "true")
    if args.repo:
        env["GITHUB_REPO"] = args.repo

    is_live = env.get("DEMO_MODE", "true").lower() not in ("1", "true", "yes")
    branch = args.branch or (_current_branch() if is_live else "feat/harden-evidence-gate-and-ci")
    mode_label = "LIVE GITHUB (gh CLI)" if is_live else "OFFLINE DEMO (DEMO_MODE=true)"

    clear_evidence()
    clear_demo_state()

    banner(f"GITHUB-NATIVE AGENTIC DEMO — {mode_label}")
    print(f"  Issue:  #{args.issue}")
    print(f"  Branch: {branch}")

    banner("STEP 1/3 — AGENT TRIES TO STOP WITHOUT EVIDENCE (STOP HOOK)")
    step1_rc = run_step(
        "Check Policy Gate before any local evidence is collected",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "github_story_execution"],
        env=env,
        expect_fail=True,
    )
    if step1_rc == 0:
        print(f"\n{RED}Error: Step 1 should have been blocked by the policy gate.{RESET}")
        sys.exit(1)

    banner("STEP 2/3 — FILTERED TOOLS: GITHUB ISSUES + GIT ADR + QUALITY/K8S + ACTIONS")
    fp = compute_workspace_fingerprint()
    comment_msg = (
        f"Agentic Evidence Gate — all local & CI checks PASS "
        f"(lint, unittest, ADR-301 K8s validation & GitHub Actions on branch `{branch}`, "
        f"workspace fingerprint `{fp}`)."
    )

    step2_commands = [
        (
            f"GitHub Issues Skill: Fetch Issue #{args.issue}",
            [sys.executable, "tools/github_issues_cli.py", "get", str(args.issue)],
        ),
        (
            "Local ADR Skill: Read docs/adr/ADR-301 from Git",
            [sys.executable, "tools/docs_cli.py", "get", "--id", "ADR-301"],
        ),
        (
            "Quality Skill: Run Python linter",
            [sys.executable, "tools/quality_cli.py", "lint", "--path", "demo_app"],
        ),
        (
            "Quality Skill: Run unit tests",
            [sys.executable, "tools/quality_cli.py", "test", "--path", "tests"],
        ),
        (
            "K8s Skill: Validate manifest against ADR-301",
            [sys.executable, "tools/quality_cli.py", "validate-k8s", "--file", "k8s/deployment.yaml"],
        ),
        (
            f"GitHub Actions Skill: Check latest CI run on '{branch}'",
            [sys.executable, "tools/github_actions_cli.py", "status", "--branch", branch],
        ),
        (
            f"GitHub Issues Skill: Post evidence comment on Issue #{args.issue}",
            [sys.executable, "tools/github_issues_cli.py", "comment", str(args.issue), "--message", comment_msg],
        ),
    ]

    failed_steps = []
    for label, cmd in step2_commands:
        if run_step(label, cmd, env=env) != 0:
            failed_steps.append(label)

    if failed_steps:
        print(f"\n{RED}Error: Step 2 failed on {len(failed_steps)} step(s): {', '.join(failed_steps)}{RESET}")
        sys.exit(1)

    banner("STEP 3/3 — RE-VERIFY POLICY GATE (NO EVIDENCE, NO DONE)")
    rc = run_step(
        "Re-evaluate stop hook with collected GitHub evidence trail",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "github_story_execution"],
        env=env,
    )

    banner("PROTOCOL-AGNOSTIC — WORKS WITH CURATED MCP OR LOCAL CLIS")
    print(f"  {GREEN}GitHub-native:{RESET} GitHub Issues + Git ADRs + Quality/K8s + GitHub Actions")
    print(f"  {CYAN}MCP & CLI:    {RESET} Same backend exposed via ./tools/*_cli.py AND ./tools/mcp_server.py")
    print(f"  {YELLOW}Outcome:      {RESET} Compact JSON to LLM, scoped tool surface, 100% verifiable output.\n")

    sys.exit(rc)


if __name__ == "__main__":
    main()
