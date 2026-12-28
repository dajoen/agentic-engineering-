#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

REPO_URL="${1:-git@github.com:dajoen/agentic-engineering-.git}"
COMMIT_MSG="${2:-}"

echo "============================================================"
echo " Pushing Agentic DevOps Framework to:"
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
  git commit -m "${COMMIT_MSG:-feat: initial agentic DevOps framework (MCP & CLI, skills, subagents & evidence hooks)}"
elif ! git diff --cached --quiet; then
  git commit -m "${COMMIT_MSG:-chore: update agentic DevOps framework}"
else
  UNSTAGED="$(git status --short)"
  if [ -n "$UNSTAGED" ]; then
    echo "Notice: unstaged changes detected (NOT auto-staged):"
    echo "$UNSTAGED"
    echo "Stage desired files first with 'git add <files>' and re-run this script."
  else
    echo "No new changes to commit."
  fi
fi

CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
echo ""
echo "Pushing branch '$CURRENT_BRANCH' to origin/$CURRENT_BRANCH..."
git push -u origin "$CURRENT_BRANCH"
echo "Done! View your repository at: ${REPO_URL%.git}"
