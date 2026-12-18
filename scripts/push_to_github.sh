#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

REPO_URL="${1:-https://github.com/dajoen/agentic-engineering-.git}"

echo "============================================================"
echo " Pushing Agentic DevOps Framework naar:"
echo " $REPO_URL"
echo "============================================================"

if [ ! -d ".git" ]; then
  git init -b main
fi

if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REPO_URL"
else
  git remote add origin "$REPO_URL"
fi

git add .
if ! git diff --cached --quiet; then
  git commit -m "feat: initial agentic DevOps framework (no-MCP, skills, subagents & evidence hooks)"
else
  echo "Geen nieuwe wijzigingen om te committen."
fi

if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  echo "Geen commits aanwezig om te pushen." >&2
  exit 1
fi

git branch -M main

echo ""
echo "Nu pushen naar origin/main..."
git push -u origin main
echo "Klaar! Bekijk je repo op: ${REPO_URL%.git}"
