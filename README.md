# Agentic DevOps Engineering Framework (MCP & Local CLI Edition)

A lightweight, production-oriented AI engineering framework for DevOps and Software Engineers that works out-of-the-box across **GitHub Copilot / Copilot CLI**, **Claude Code**, **OpenCode**, **Antigravity CLI**, and **Cursor**.

It is **tool- and protocol-agnostic**: canonical instructions, micro-skills, and subagents live once in `AGENTS.md` and `.agents/` with thin tool adapters, while **curated MCP servers** and **local CLI wrappers** share the **exact same token-reduction and deterministic quality guardrails**.

## Architecture at a Glance

```text
                    ┌─────────────────────────────────────────┐
                    │   AI Coding Agent + Smart Models        │
                    │  (AGENTS.md + tool adapters)            │
                    └────────────────────┬────────────────────┘
                                         │ delegates selectively
                ┌────────────────────────┼────────────────────────┐
                ▼                        ▼                        ▼
      ┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
      │    Subagents     │     │   Micro-Skills   │     │ Policy & Hooks   │
      │ .agents/agents/  │     │ .agents/skills/  │     │ policies/ hooks/ │
      │ - orchestrator   │     │ - github-issues  │     │ - evidence-policy│
      │ - story-writer   │     │ - github-actions │     │ - verify_evidence│
      │ - story-executor │     │ - adr-docs-read  │     │   (Stop Gate)    │
      │ - code-reviewer  │     │ - jira/bamboo    │     └────────┬─────────┘
      │ - platform-ops   │     │ - python-lint    │              │ verifies
      └────────┬─────────┘     └────────┬─────────┘              ▼
               └──────────────┬─────────┘             .evidence/evidence_log.jsonl
                              ▼                                  ▲
                 ┌─────────────────────────┐                     │ writes evidence
                 │  Filtered Tools Layer   ├─────────────────────┘
                 │  MCP Server & Local CLI │
                 │  ./tools/mcp_server.py  │  <-- Curated schemas, pre-filtered JSON,
                 │  ./tools/*_cli.py       │      same deterministic evidence trail!
                 └─────────────────────────┘
```

## Multi-Tool Compatibility (Single Source of Truth)

Canonical definitions live in `AGENTS.md`, `.agents/skills/`, `.agents/agents/`, `tools/`, and `hooks/verify_evidence.py`. Thin adapters wire each AI coding tool with zero content duplication:

| Tool | Instructions | Skills | Subagents | Stop Hook | Curated MCP Server |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **GitHub Copilot / Copilot CLI** | `AGENTS.md` + `.github/copilot-instructions.md` | `.agents/skills/` (symlinked at `.github/skills/`) | `.github/agents/*.agent.md` -> `.agents/agents/` | `.github/hooks/hooks.json` | `.vscode/mcp.json.example` (or `~/.copilot/mcp-config.json` from `.mcp.json`) |
| **Claude Code** | `CLAUDE.md` (`@AGENTS.md`) | `.claude/skills/` -> `.agents/skills/` | `.claude/agents/*.md` -> `.agents/agents/` | `.claude/settings.json` (`--hook-format claude`) | `.mcp.json` |
| **OpenCode** | `AGENTS.md` | `.agents/skills/` (native) | `.opencode/agents/*.md` -> `.agents/agents/` | Instruction-driven + Git `pre-push` & CI gate* | `opencode.json` |
| **Antigravity CLI** | `AGENTS.md` (native) | `.agents/skills/` (native) | `.agents/agents/` | `.agents/hooks.json` (`--hook-format antigravity`) | `.agents/plugins/agentic-devops/mcp_config.json` |

*\*OpenCode does not support a blocking pre-stop hook; enforcement falls back to the agent workflow, `hooks/install_git_hooks.sh` (`pre-push`), and `.github/workflows/ci.yml`.*

> **Tip (`AGENT_TASK_TYPE`):** In Claude Code and Antigravity CLI, the Stop hook runs with `--only-when-dirty` (enforcing `code_review` whenever code/manifests are modified, while leaving pure Q&A turns unblocked). Set `AGENT_TASK_TYPE=github_story_execution` (or any policy in `policies/evidence-policy.yaml`) to enforce a full workflow strictly.

## Choosing MCP vs. Local CLI Wrappers

| Integration Layer | Best Used When | Key Token & Quality Rule |
| :--- | :--- | :--- |
| **Curated MCP Server** (`tools/mcp_server.py`) | Standardized OAuth/auth, IDE-native tool discovery, shared org integrations | Scope active toolsets per role (avoid loading 50+ schemas every turn) and return compact, pre-filtered payloads |
| **Local CLI Wrappers** (`tools/*_cli.py`) | Strict SecOps environments without MCP, CI/CD parity, zero-daemon simplicity | Filter logs locally (`--errors-only`), project compact JSON, and record evidence automatically |
| **Hybrid (Recommended)** | Real teams using curated MCP tools for external SaaS + local CLIs for lint, tests, K8s validation, and CI gates | Both layers feed the exact same **Evidence Policy Gate** |

## Token Reduction Playbook (7 Levers)
1. **Curate MCP tool surfaces (schema budget):** Enabling dozens of MCP servers injects 15k–30k tokens of tool schemas *before turn 1*. Scope MCP servers per subagent, disable unused tools, or use deferred tool loading.
2. **Pre-filter at the tool edge (CLI or MCP):** Distill 10,000-line CI logs or massive API responses into compact JSON (`--errors-only`, field projection, pagination caps).
3. **Progressive disclosure via micro-skills:** Keep root instructions thin (`< 40` lines) and load focused `SKILL.md` files just-in-time.
4. **Context isolation via subagents:** Separate exploration, implementation, and review so dead-ends stay out of the main thread.
5. **Scoped reads & diffs:** Fetch one issue, one ADR, or one diff slice rather than entire boards or directories.
6. **Model routing / tiering:** Use fast, low-cost models for routine checks/boilerplate and reserve top reasoning models for design and complex debugging.
7. **Session hygiene & compaction:** Compact or start fresh between stories instead of dragging stale conversation history.

## Quality Optimization Playbook (6 Levers)
1. **Deterministic validators over prompting:** Offload mechanical rules to linters, unit tests, and structured YAML/K8s validators (zero hallucination, zero retry loops).
2. **Evidence Policy & Stop Gate ("No Evidence, No Done"):** Require timestamped, **workspace-fingerprinted** proof so any post-check edit invalidates stale results.
3. **Independent review context:** Delegate code review to a clean `code-reviewer` subagent rather than reviewing in the same context that wrote the code.
4. **Grounded domain context:** Anchor generation in versioned ADRs (`docs/adr/`) or Confluence runbooks to prevent architectural drift.
5. **One gate everywhere:** Enforce the exact same `hooks/verify_evidence.py` gate in the local Stop Hook, Git `pre-push` hook, and GitHub Actions PR gate.
6. **Safe sandbox (`DEMO_MODE=true`):** Test every workflow offline without touching production trackers or clusters.

## Quick Start (Zero Dependencies — Python 3.10+)

### 1. Run the Live Stage Demo (GitHub-native, no Atlassian required)
**100% offline (`DEMO_MODE=true`):**
```bash
python3 demo_runner_github.py
```
**Live against real GitHub Issues & GitHub Actions (via `gh` CLI):**
```bash
python3 demo_runner_github.py --live --issue 2
```
**Enterprise/Atlassian reference (Jira + Bamboo + Confluence + Rancher, offline):**
```bash
python3 demo_runner.py
```

### 2. Try the Curated Zero-Dependency MCP Server
Project MCP configs are pre-wired for **Claude Code** (`.mcp.json`), **OpenCode** (`opencode.json`), and **Antigravity CLI** (`.agents/plugins/agentic-devops/mcp_config.json`). For VS Code / Copilot, copy `.vscode/mcp.json.example` to `.vscode/mcp.json` (or connect any stdio MCP client to `python3 tools/mcp_server.py`). You can also test a live JSON-RPC call directly from the terminal:
```bash
printf '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"get_ci_error_logs","arguments":{"run_id":52291855600,"errors_only":true}}}\n' | python3 tools/mcp_server.py
```

### 3. Test Individual CLI Tools and the Policy Gate
```bash
# Validate a broken Kubernetes manifest (fails deterministically on ADR-301)
python3 tools/quality_cli.py validate-k8s --file k8s/deployment-broken-demo.yaml --no-evidence

# Validate the compliant Kubernetes manifest (PASS)
python3 tools/quality_cli.py validate-k8s --file k8s/deployment.yaml

# Inspect compact error lines from a failed GitHub Actions run
python3 tools/github_actions_cli.py logs --run-id 52291855600 --errors-only
```

### 4. Switch to Real Internal Systems
Copy `.env.example` to `.env`, set `DEMO_MODE=false`, and configure your own tokens and internal URLs for GitHub, Jira, Bamboo, Confluence, or Rancher.

## Supported DevOps Workflows
- **Curated MCP Server**: `tools/mcp_server.py` (5 focused, pre-filtered, evidence-logging tools over JSON-RPC 2.0 stdio; config example in `.vscode/mcp.json.example`)
- **GitHub-native**: GitHub Issues (`github_issues_cli.py`), GitHub Actions (`github_actions_cli.py`), local Git ADRs (`docs_cli.py`), and CI PR Gate (`.github/workflows/ci.yml`)
- **Enterprise / Atlassian**: Jira (`jira_cli.py`), Bamboo (`bamboo_cli.py`), Confluence (`confluence_cli.py`)
- **Rancher & Kubernetes**: Inspect clusters, workloads, and pods (`rancher_k8s_cli.py`), structured YAML manifest validation (`quality_cli.py`)
- **Quality & Review**: Python linting, unit tests, and workspace-bound Evidence Policy Gate (`hooks/verify_evidence.py`)
