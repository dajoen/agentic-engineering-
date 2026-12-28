---
name: python-lint-test
description: Voer lokale Python linting en unit tests uit en leg automatisch bewijs vast.
---

# Skill: Python Lint & Test

## Commando's
- **Lint uitvoeren**:
  `python3 tools/quality_cli.py lint --path demo_app`
- **Unit tests uitvoeren**:
  `python3 tools/quality_cli.py test --path tests`

## Bewijs
Beide commando's schrijven automatisch een tijdgestempelde, aan de workspace-state gekoppelde uitvoerregel (`lint_passed`, `tests_passed`) naar `.evidence/evidence_log.jsonl`.
