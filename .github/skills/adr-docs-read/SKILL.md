---
name: adr-docs-read
description: Zoek en lees lokale ADR's en runbooks in docs/ als lichtgewicht Git-alternatief voor Confluence.
---

# Skill: Local ADR & Docs Read

## Commando's
- **ADR's / runbooks doorzoeken**:
  `python3 tools/docs_cli.py search --query "probes"`
- **Specifieke ADR lezen (samengevat)**:
  `python3 tools/docs_cli.py get --id ADR-301`
