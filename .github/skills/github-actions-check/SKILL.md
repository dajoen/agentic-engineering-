---
name: github-actions-check
description: Inspecteer GitHub Actions workflow runs en haal compacte foutlogs op zonder log-overkill.
---

# Skill: GitHub Actions Check

## Commando's
- **Laatste runstatus ophalen**:
  `python3 tools/github_actions_cli.py status --branch main`
- **Compacte foutsamenvatting (max 15 relevante foutregels)**:
  `python3 tools/github_actions_cli.py logs --run-id 52291855600 --errors-only`
- **Workflow triggeren (na lokale checks)**:
  `python3 tools/github_actions_cli.py trigger --workflow ci.yml --branch main`

## Regel
Stuur nooit volledige ruwe GitHub Actions logs naar de LLM; gebruik altijd `--errors-only`.
