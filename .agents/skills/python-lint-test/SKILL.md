---
name: python-lint-test
description: Run local Python linting and unit tests and automatically record verifiable evidence.
---

# Skill: Python Lint & Test

## Commands
- **Run linter**:
  `python3 tools/quality_cli.py lint --path demo_app`
- **Run unit tests**:
  `python3 tools/quality_cli.py test --path tests`

## Evidence
Both commands automatically write a timestamped, workspace-bound entry (`lint_passed`, `tests_passed`) to `.evidence/evidence_log.jsonl`.
