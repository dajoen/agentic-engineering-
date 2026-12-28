---
name: jira-story-read-write
description: Read, create, and update Jira stories via the local Jira CLI wrapper (or an equivalent curated MCP tool).
---

# Skill: Jira Story Read & Write

## Commands
- **Read a story**:
  `python3 tools/jira_cli.py get DEVOPS-142`
- **Create a new story**:
  `python3 tools/jira_cli.py create --summary "Title" --description "Description" --criteria "AC1;AC2"`
- **Post evidence comment & transition status**:
  `python3 tools/jira_cli.py comment DEVOPS-142 --message "Implemented and verified (lint/test/k8s PASS)."`
  `python3 tools/jira_cli.py transition DEVOPS-142 --status "In Review"`

## Token Tip
Always fetch one specific ticket instead of entire sprints or boards.
