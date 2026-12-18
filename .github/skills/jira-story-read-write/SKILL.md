---
name: jira-story-read-write
description: Lees, maak en update Jira-stories via de lokale Jira CLI zonder MCP.
---

# Skill: Jira Story Read & Write

## Commando's
- **Story ophalen**:
  `python3 tools/jira_cli.py get DEVOPS-142`
- **Nieuwe story aanmaken**:
  `python3 tools/jira_cli.py create --summary "Titel" --description "Beschrijving" --criteria "AC1;AC2"`
- **Bewijs-comment plaatsen & status updaten**:
  `python3 tools/jira_cli.py comment DEVOPS-142 --message "Geïmplementeerd en gevalideerd (lint/test/k8s PASS)."`
  `python3 tools/jira_cli.py transition DEVOPS-142 --status "In Review"`

## Token-tip
Haal altijd één specifiek ticket op in plaats van hele sprints of borden.
