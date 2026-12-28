---
name: confluence-docs-sync
description: Search, read, and update Confluence runbooks and ADRs via the local CLI.
---

# Skill: Confluence Docs Sync

## Commands
- **Search runbooks / ADRs**:
  `python3 tools/confluence_cli.py search --query "kubernetes probes"`
- **Read a specific page (compact)**:
  `python3 tools/confluence_cli.py get --page-id CONF-301`
- **Append documentation update**:
  `python3 tools/confluence_cli.py update --page-id CONF-301 --note "Added probes per DEVOPS-142"`
