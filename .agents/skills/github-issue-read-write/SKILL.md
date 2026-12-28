---
name: github-issue-read-write
description: Read, create, and comment on GitHub Issues via the local CLI or curated MCP server (offline demo or live gh CLI).
---

# Skill: GitHub Issue Read & Write

## Commands
- **Read an issue**:
  `python3 tools/github_issues_cli.py get 142`
- **Create a new issue**:
  `python3 tools/github_issues_cli.py create --title "Title" --body "Description" --labels "devops,adr-301"`
- **Post an evidence comment**:
  `python3 tools/github_issues_cli.py comment 142 --message "Lint, tests, K8s & GitHub Actions: all PASS."`

## Token Tip
Always fetch one specific issue instead of entire issue lists or project boards.
