#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

REPO_URL="${1:-https://github.com/dajoen/agentic-engineering-.git}"
COMMIT_MSG="${2:-}"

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

HAS_COMMITS=true
if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  HAS_COMMITS=false
fi

if [ "$HAS_COMMITS" = false ]; then
  git add .
  git commit -m "${COMMIT_MSG:-feat: initial agentic DevOps framework (no-MCP, skills, subagents & evidence hooks)}"
elif ! git diff --cached --quiet; then
  git commit -m "${COMMIT_MSG:-chore: update agentic DevOps framework}"
else
  UNSTAGED="$(git status --short)"
  if [ -n "$UNSTAGED" ]; then
    echo "Let op: er zijn nog niet-gestagede wijzigingen (worden NIET blind toegevoegd):"
    echo "$UNSTAGED"
    echo "Stage gewenste bestanden eerst met 'git add <bestanden>' en draai dit script opnieuw."
  else
    echo "Geen nieuwe wijzigingen om te committen."
  fi
fi

CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
echo ""
echo "Nu pushen van branch '$CURRENT_BRANCH' naar origin/$CURRENT_BRANCH..."
git push -u origin "$CURRENT_BRANCH"
echo "Klaar! Bekijk je repo op: ${REPO_URL%.git}"
