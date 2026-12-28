---
name: github-issue-read-write
description: Lees, maak en update GitHub Issues via de lokale CLI (offline demo of live gh CLI, zonder MCP).
---

# Skill: GitHub Issue Read & Write

## Commando's
- **Issue ophalen**:
  `python3 tools/github_issues_cli.py get 142`
- **Nieuw issue aanmaken**:
  `python3 tools/github_issues_cli.py create --title "Titel" --body "Beschrijving" --labels "devops,adr-301"`
- **Bewijs-comment plaatsen**:
  `python3 tools/github_issues_cli.py comment 142 --message "Lint, tests, K8s & GitHub Actions: allen PASS."`

## Token-tip
Haal altijd één specifiek issue op in plaats van hele issue-lijsten of projectborden.
