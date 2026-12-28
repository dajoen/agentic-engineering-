---
name: evidence-verification
description: Verify via the policy gate that all required evidence entries are present, fresh, and valid before stopping.
---

# Skill: Evidence Verification Gate

## Command
```bash
python3 hooks/verify_evidence.py --task-type <github_story_execution|story_execution|code_review|story_writing|platform_deploy>
```

## Action on BLOCKED (exit code 2)
Read `missing_evidence`, `failed_evidence`, and `stale_evidence` in the JSON output, run only the required local tool checks, and re-run verification.
