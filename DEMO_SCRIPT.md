# Stage Runbook — Live Demo (3–5 minutes, GitHub-Native + MCP)

Use this runbook during your presentation for a smooth live demo **without needing an Atlassian environment**. Works **100% offline** (`DEMO_MODE=true`), **live on GitHub** (`--live` via `gh` CLI), and via **curated MCP** (`tools/mcp_server.py`).

## Preparation (1 minute before the talk)
1. Open a terminal in the repository root (`presentatie-ai`).
2. Increase the terminal font size (16–18pt) so the audience can read along easily.
3. Optionally open `AGENTS.md`, `policies/evidence-policy.yaml`, `.github/workflows/ci.yml`, and `tools/mcp_server.py` in your editor tabs.
4. Tip: Demo mutations go to `.evidence/demo_state/`, so you can rehearse freely without dirtying `demo_data/` in Git.

## Live Demo Steps on Stage

### 1. Show the Structure (30 sec)
- Open `.agents/agents/` and `.agents/skills/` (symlinked to `.github/`, `.claude/`, and `.opencode/`): *"Notice how small each skill is — under 30 lines. That keeps token overhead tiny and portable across Copilot, Claude Code, OpenCode, and Antigravity."*
- Open `policies/evidence-policy.yaml`: *"This is where we define 'done' deterministically — including a workspace fingerprint so code edits invalidate stale checks."*

### 2. Run the Full GitHub-Native End-to-End Demo (90 sec)
**100% offline (no Wi-Fi required):**
```bash
python3 demo_runner_github.py
```
**Or live against your own GitHub repository (`dajoen/agentic-engineering-`):**
```bash
python3 demo_runner_github.py --live --issue 2
```
Walk the audience through what happens:
- **Step 1 (Red / BLOCKED)**: The agent tries to stop without evidence -> the stop hook blocks immediately (exit code `2`) and lists the exact 7 missing checks.
- **Step 2 (Filtered tools)**: Fetch GitHub Issue, read `docs/adr/ADR-301` from Git, run Python lint, unit tests, K8s validation, check GitHub Actions run status, and post an **evidence summary comment back to the GitHub Issue** — all compact JSON.
- **Step 3 (Green / PASS)**: The stop hook verifies all 7 fresh, workspace-bound evidence entries and returns green (exit code `0`).

### 3. Bonus: Show How a Broken Manifest Gets Caught (30 sec)
```bash
python3 tools/quality_cli.py validate-k8s --file k8s/deployment-broken-demo.yaml --no-evidence
```
*"Mechanical rules belong in deterministic validators, not prompt hope."*

### 4. Bonus: Token Savings via Pre-Filtering — Same Backend over CLI OR MCP (45 sec)
**Via local CLI:**
```bash
python3 tools/github_actions_cli.py logs --run-id 52291855600 --errors-only
```
**Via the curated 5-tool MCP server (`tools/mcp_server.py`):**
```bash
printf '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"get_ci_error_logs","arguments":{"run_id":52291855600,"errors_only":true}}}\n' | python3 tools/mcp_server.py
```
*"Whether you call it over CLI or a curated MCP server, the winning pattern is identical: small tool surface, server-side pre-filtering, and automatic evidence logging."*

Optionally open the live GitHub Actions run (`.github/workflows/ci.yml`): the exact same `hooks/verify_evidence.py --github-summary` enforces the PR Quality Gate with a Markdown evidence table and downloadable `.evidence/evidence_log.jsonl` artifact.

> **Enterprise/Atlassian variant also included:** Run `python3 demo_runner.py` to demonstrate Jira + Bamboo + Confluence + Rancher using the exact same architecture.
