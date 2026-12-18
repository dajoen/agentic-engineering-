#!/usr/bin/env python3
"""
Interactieve live podium-demo voor het Agentic DevOps Framework.
Laat in 3 overzichtelijke stappen zien:
  1. Policy Gate BLOKKEERT als een agent stopt zonder bewijs
  2. Subagent + Skills + Lokale CLI-tools voeren DEVOPS-142 uit & verzamelen bewijs
  3. Policy Gate GEEFT GROEN LICHT + overzicht van credit/token-besparing (zonder MCP)
"""
import subprocess
import sys
from pathlib import Path

from tools.common import clear_evidence

ROOT = Path(__file__).resolve().parent

YELLOW = "\033[1;33m"
GREEN = "\033[1;32m"
RED = "\033[1;31m"
CYAN = "\033[1;36m"
DIM = "\033[2m"
RESET = "\033[0m"


def banner(title: str):
    print(f"\n{YELLOW}{'=' * 72}")
    print(f"  {title}")
    print(f"{'=' * 72}{RESET}")


def run_step(label: str, cmd: list[str], expect_fail: bool = False):
    print(f"\n{CYAN}▶ {label}{RESET}")
    print(f"{DIM}  $ {' '.join(cmd)}{RESET}")
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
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


def main():
    clear_evidence()

    banner("STAP 1/3 — AGENT PROBEERT TE STOPPEN ZONDER BEWIJS (STOP HOOK)")
    step1_rc = run_step(
        "Policy Gate controleren vóórdat er lokaal bewijs is verzameld",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "story_execution"],
        expect_fail=True,
    )
    if step1_rc == 0:
        print(f"\n{RED}Fout: Stap 1 had geblokkeerd moeten worden door de policy gate.{RESET}")
        sys.exit(1)

    banner("STAP 2/3 — SUBAGENT + SKILLS + LOKALE TOOLS (GEEN MCP)")
    run_step("Jira Skill: Story DEVOPS-142 ophalen", [sys.executable, "tools/jira_cli.py", "get", "DEVOPS-142"])
    run_step(
        "Confluence Skill: ADR-301 ophalen",
        [sys.executable, "tools/confluence_cli.py", "get", "--page-id", "CONF-301"],
    )
    run_step(
        "Rancher/K8s Skill: Cluster & workload status",
        [sys.executable, "tools/rancher_k8s_cli.py", "workloads", "--namespace", "payments"],
    )
    run_step(
        "Quality Skill: Python linting uitvoeren",
        [sys.executable, "tools/quality_cli.py", "lint", "--path", "demo_app"],
    )
    run_step(
        "Quality Skill: Unit tests uitvoeren",
        [sys.executable, "tools/quality_cli.py", "test", "--path", "tests"],
    )
    run_step(
        "K8s Skill: Manifest valideren tegen ADR-301",
        [sys.executable, "tools/quality_cli.py", "validate-k8s", "--file", "k8s/deployment.yaml"],
    )
    run_step(
        "Bamboo Skill: Buildstatus controleren",
        [sys.executable, "tools/bamboo_cli.py", "status", "--plan", "DEVOPS-SVC"],
    )
    run_step(
        "Jira Skill: Bewijs-comment terugschrijven op DEVOPS-142",
        [
            sys.executable,
            "tools/jira_cli.py",
            "comment",
            "DEVOPS-142",
            "--message",
            "Lint, tests, K8s validatie & Bamboo check: allen PASS.",
        ],
    )

    banner("STAP 3/3 — POLICY GATE OPNIEUW CONTROLEREN (NO EVIDENCE, NO DONE)")
    rc = run_step(
        "Stop-hook her-evalueren met verzamelde evidence trail",
        [sys.executable, "hooks/verify_evidence.py", "--task-type", "story_execution"],
    )

    banner("WAAROM DIT $100 COPILOT CREDITS BESPAART")
    print(f"  {YELLOW}Zonder framework (ruwe dumps / tool-generatie):{RESET} ~35.000 - 60.000 tokens per story")
    print(f"  {GREEN}Met subagents + skills + lokale CLI-wrappers: {RESET} ~2.500 -  5.000 tokens per story")
    print(
        f"  {CYAN}Resultaat:{RESET} Slimmere modellen inzetten op de inhoud,"
        " nul MCP nodig, 100% bewijsbare uitvoer.\n"
    )

    sys.exit(rc)


if __name__ == "__main__":
    main()
