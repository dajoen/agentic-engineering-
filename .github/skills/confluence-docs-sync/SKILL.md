---
name: confluence-docs-sync
description: Zoek en synchroniseer Confluence runbooks en ADR's via de lokale CLI.
---

# Skill: Confluence Docs Sync

## Commando's
- **Runbooks/ADR's zoeken**:
  `python3 tools/confluence_cli.py search --query "kubernetes probes"`
- **Specifieke pagina lezen (samengevat)**:
  `python3 tools/confluence_cli.py get --page-id CONF-301`
- **Pagina bijwerken met nieuwe documentatie**:
  `python3 tools/confluence_cli.py update --page-id CONF-301 --note "Probes toegevoegd conform DEVOPS-142"`
