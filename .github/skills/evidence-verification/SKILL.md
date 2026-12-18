---
name: evidence-verification
description: Controleer via de policy gate of alle verplichte bewijsstukken aanwezig en geldig zijn voordat je stopt.
---

# Skill: Evidence Verification Gate

## Commando
```bash
python3 hooks/verify_evidence.py --task-type <story_execution|code_review|story_writing|platform_deploy>
```

## Actie bij BLOCKED (exit code 2)
Lees het veld `missing_evidence` in de JSON-output, voer alleen de ontbrekende lokale tool-checks uit en draai de verificatie opnieuw.
