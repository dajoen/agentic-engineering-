---
name: bamboo-build-check
description: Inspect Bamboo builds and fetch compact failure summaries without log bloat.
---

# Skill: Bamboo Build Check

## Commands
- **Fetch latest build status**:
  `python3 tools/bamboo_cli.py status --plan DEVOPS-SVC`
- **Compact error summary (max 15 relevant error lines)**:
  `python3 tools/bamboo_cli.py logs --build DEVOPS-SVC-88 --errors-only`
- **Trigger a build (after local checks)**:
  `python3 tools/bamboo_cli.py trigger --plan DEVOPS-SVC`

## Rule
Never send full raw build logs to the LLM; always use `--errors-only`.
