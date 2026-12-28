#!/usr/bin/env python3
"""
GitHub-Native Live Podium-Demo voor het Agentic DevOps Framework (zonder Atlassian & zonder MCP).
Werkt zowel:
  - 100% offline: python3 demo_runner_github.py                 (DEMO_MODE=true)
  - Live op GitHub: python3 demo_runner_github.py --live --issue 2

Laat in 3 overzichtelijke stappen zien:
  1. Policy Gate BLOKKEERT als een agent stopt zonder bewijs (exit 2)
  2. GitHub Issues + lokale ADR + Quality/K8s + GitHub Actions verzamelen deterministisch bewijs
  3. Policy Gate GEEFT GROEN LICHT (exit 0) met workspace-gekoppelde evidence trail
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
            status_txt = f"{RED}GEBLOKKEERD zoals verwacht (exit {proc.returncode}){RESET}"
        else:
            status_txt = f"{RED}FOUT: onverwachte PASS terwijl blokkade verwacht was (exit 0){RESET}"
    elif proc.returncode == 0:
        status_txt = f"{GREEN}OK (exit 0){RESET}"
    else:
        status_txt = f"{RED}FOUT (exit {proc.returncode}){RESET}"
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
    parser = argparse.ArgumentParser(description="GitHub-native Agentic DevOps Demo (offline of live)")
    parser.add_argument("--live", action="store_true", help="Praat live tegen GitHub via 'gh' CLI (DEMO_MODE=false)")
    parser.add_argument("--issue", type=int, default=142, help="GitHub Issue nummer (default: 142 in demo-mode)")
    parser.add_argument("--branch", default=None, help="Branch om GitHub Actions status op te controleren")
    parser.add_argument("--repo", default=None, help="Optioneel: owner/repo override voor live modus")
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

    banner("STAP 1/3 — AGENT PROBEERT TE STOPPEN ZONDER BEWIJS (STOP HOOK)")
    step1_rc = run_step(
        "Policy Gate controleren vóórdat er lokaal bewijs is verzameld",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "github_story_execution"],
        env=env,
        expect_fail=True,
    )
    if step1_rc == 0:
        print(f"\n{RED}Fout: Stap 1 had geblokkeerd moeten worden door de policy gate.{RESET}")
        sys.exit(1)

    banner("STAP 2/3 — GITHUB ISSUES + GIT ADR + QUALITY/K8S + GITHUB ACTIONS (GEEN MCP)")
    fp = compute_workspace_fingerprint()
    comment_msg = (
        f"Agentic Evidence Gate — alle lokale & CI checks PASS "
        f"(lint, unittest, ADR-301 K8s validatie & GitHub Actions op branch `{branch}`, "
        f"workspace fingerprint `{fp}`)."
    )

    step2_commands = [
        (
            f"GitHub Issues Skill: Issue #{args.issue} ophalen",
            [sys.executable, "tools/github_issues_cli.py", "get", str(args.issue)],
        ),
        (
            "Local ADR Skill: docs/adr/ADR-301 ophalen uit Git",
            [sys.executable, "tools/docs_cli.py", "get", "--id", "ADR-301"],
        ),
        (
            "Quality Skill: Python linting uitvoeren",
            [sys.executable, "tools/quality_cli.py", "lint", "--path", "demo_app"],
        ),
        (
            "Quality Skill: Unit tests uitvoeren",
            [sys.executable, "tools/quality_cli.py", "test", "--path", "tests"],
        ),
        (
            "K8s Skill: Manifest valideren tegen ADR-301",
            [sys.executable, "tools/quality_cli.py", "validate-k8s", "--file", "k8s/deployment.yaml"],
        ),
        (
            f"GitHub Actions Skill: Laatste CI run op '{branch}' controleren",
            [sys.executable, "tools/github_actions_cli.py", "status", "--branch", branch],
        ),
        (
            f"GitHub Issues Skill: Bewijs-comment terugschrijven op Issue #{args.issue}",
            [sys.executable, "tools/github_issues_cli.py", "comment", str(args.issue), "--message", comment_msg],
        ),
    ]

    failed_steps = []
    for label, cmd in step2_commands:
        if run_step(label, cmd, env=env) != 0:
            failed_steps.append(label)

    if failed_steps:
        print(f"\n{RED}Fout: Stap 2 faalde op {len(failed_steps)} onderdeel(en): {', '.join(failed_steps)}{RESET}")
        sys.exit(1)

    banner("STAP 3/3 — POLICY GATE OPNIEUW CONTROLEREN (NO EVIDENCE, NO DONE)")
    rc = run_step(
        "Stop-hook her-evalueren met verzamelde GitHub evidence trail",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "github_story_execution"],
        env=env,
    )

    banner("ZERO VENDOR LOCK-IN — ZELFDE FRAMEWORK, GEEN ATLASSIAN NODIG")
    print(f"  {GREEN}GitHub-native:{RESET} GitHub Issues + Git ADR's + Quality/K8s + GitHub Actions")
    print(f"  {CYAN}Enterprise:   {RESET} Jira + Confluence + Rancher/K8s + Bamboo (exact dezelfde gate!)")
    print(f"  {YELLOW}Resultaat:    {RESET} Compacte JSON naar LLM, nul MCP, 100% bewijsbare uitvoer.\n")

    sys.exit(rc)


if __name__ == "__main__":
    main()
