---
name: github-actions-check
description: Inspect GitHub Actions workflow runs and fetch compact failure logs without log bloat.
---

# Skill: GitHub Actions Check

## Commands
- **Fetch latest run status**:
  `python3 tools/github_actions_cli.py status --branch main`
- **Compact error summary (max 15 relevant error lines)**:
  `python3 tools/github_actions_cli.py logs --run-id 52291855600 --errors-only`
- **Trigger a workflow (after local checks)**:
  `python3 tools/github_actions_cli.py trigger --workflow ci.yml --branch main`

## Rule
Never send full raw GitHub Actions logs to the LLM; always use `--errors-only`.
