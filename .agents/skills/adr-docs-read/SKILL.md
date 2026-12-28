---
name: adr-docs-read
description: Search and read local ADRs and runbooks in docs/ as a lightweight Git-native alternative to Confluence.
---

# Skill: Local ADR & Docs Read

## Commands
- **Search ADRs / runbooks**:
  `python3 tools/docs_cli.py search --query "probes"`
- **Read a specific ADR (compact summary)**:
  `python3 tools/docs_cli.py get --id ADR-301`
