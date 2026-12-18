---
name: bamboo-build-check
description: Inspecteer Bamboo builds en haal compacte failure-samenvattingen op zonder log-overkill.
---

# Skill: Bamboo Build Check

## Commando's
- **Laatste buildstatus ophalen**:
  `python3 tools/bamboo_cli.py status --plan DEVOPS-SVC`
- **Compacte foutsamenvatting (max 15 relevante foutregels)**:
  `python3 tools/bamboo_cli.py logs --build DEVOPS-SVC-88 --errors-only`
- **Build triggeren (na lokale checks)**:
  `python3 tools/bamboo_cli.py trigger --plan DEVOPS-SVC`

## Regel
Stuur nooit volledige ruwe buildlogs naar de LLM; gebruik altijd `--errors-only`.
