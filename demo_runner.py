#!/usr/bin/env python3
"""
Interactive live stage demo for the Agentic DevOps Framework (Enterprise/Atlassian edition).
Demonstrates in 3 clear steps:
  1. Policy Gate BLOCKS when an agent stops without evidence
  2. Subagent + Skills + Local CLI tools execute DEVOPS-142 & collect evidence
  3. Policy Gate PASSES + credit/token savings summary (no MCP required)
"""
import os
import subprocess
import sys
from pathlib import Path

from tools.common import clear_demo_state, clear_evidence

ROOT = Path(__file__).resolve().parent

USE_COLOR = not os.getenv("NO_COLOR")
YELLOW = "\033[1;33m" if USE_COLOR else ""
GREEN = "\033[1;32m" if USE_COLOR else ""
RED = "\033[1;31m" if USE_COLOR else ""
CYAN = "\033[1;36m" if USE_COLOR else ""
DIM = "\033[2m" if USE_COLOR else ""
RESET = "\033[0m" if USE_COLOR else ""


def banner(title: str):
    print(f"\n{YELLOW}{'=' * 72}")
    print(f"  {title}")
    print(f"{'=' * 72}{RESET}")


def run_step(label: str, cmd: list[str], expect_fail: bool = False) -> int:
    print(f"\n{CYAN}▶ {label}{RESET}")
    print(f"{DIM}  $ {' '.join(cmd)}{RESET}")
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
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


def main():
    clear_evidence()
    clear_demo_state()

    banner("STEP 1/3 — AGENT TRIES TO STOP WITHOUT EVIDENCE (STOP HOOK)")
    step1_rc = run_step(
        "Check Policy Gate before any local evidence is collected",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "story_execution"],
        expect_fail=True,
    )
    if step1_rc == 0:
        print(f"\n{RED}Error: Step 1 should have been blocked by the policy gate.{RESET}")
        sys.exit(1)

    banner("STEP 2/3 — SUBAGENT + MICRO-SKILLS + FILTERED TOOLS")
    step2_commands = [
        ("Jira Skill: Fetch story DEVOPS-142", [sys.executable, "tools/jira_cli.py", "get", "DEVOPS-142"]),
        (
            "Confluence Skill: Fetch ADR-301",
            [sys.executable, "tools/confluence_cli.py", "get", "--page-id", "CONF-301"],
        ),
        (
            "Rancher/K8s Skill: Inspect cluster & workload status",
            [sys.executable, "tools/rancher_k8s_cli.py", "workloads", "--namespace", "payments"],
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
            "Bamboo Skill: Check build status",
            [sys.executable, "tools/bamboo_cli.py", "status", "--plan", "DEVOPS-SVC"],
        ),
        (
            "Jira Skill: Post evidence comment on DEVOPS-142",
            [
                sys.executable,
                "tools/jira_cli.py",
                "comment",
                "DEVOPS-142",
                "--message",
                "Lint, tests, K8s validation & Bamboo check: all PASS.",
            ],
        ),
    ]

    failed_steps = []
    for label, cmd in step2_commands:
        if run_step(label, cmd) != 0:
            failed_steps.append(label)

    if failed_steps:
        print(f"\n{RED}Error: Step 2 failed on {len(failed_steps)} step(s): {', '.join(failed_steps)}{RESET}")
        sys.exit(1)

    banner("STEP 3/3 — RE-VERIFY POLICY GATE (NO EVIDENCE, NO DONE)")
    rc = run_step(
        "Re-evaluate stop hook with collected evidence trail",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "story_execution"],
    )

    banner("WHY THIS SAVES $100/MO COPILOT CREDITS")
    print(f"  {YELLOW}Without framework (raw dumps / ad-hoc scripts):{RESET} ~35,000 - 60,000 tokens per story")
    print(f"  {GREEN}With subagents + skills + local CLI wrappers:  {RESET}  ~2,500 -  5,000 tokens per story")
    print(
        f"  {CYAN}Outcome:{RESET} Spend smart models on engineering substance,"
        " works with curated MCP or local CLIs, 100% verifiable output.\n"
    )

    sys.exit(rc)


if __name__ == "__main__":
    main()
