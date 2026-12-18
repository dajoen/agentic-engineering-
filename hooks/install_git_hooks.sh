#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
HOOK_FILE="$REPO_ROOT/.git/hooks/pre-push"
if [ ! -d "$REPO_ROOT/.git" ]; then
  echo "Geen .git directory gevonden. Draai eerst 'git init'."
  exit 1
fi

cat << 'EOF' > "$HOOK_FILE"
#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$(git rev-parse --show-toplevel)"
echo "[Evidence Gate] Controleren van bewijs vóór git push..."
python3 "$REPO_ROOT/hooks/verify_evidence.py" --task-type "${AGENT_TASK_TYPE:-code_review}"
EOF

chmod +x "$HOOK_FILE"
echo "Git pre-push evidence hook geïnstalleerd in $HOOK_FILE"
