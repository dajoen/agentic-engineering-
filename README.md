# Agentic DevOps Engineering Framework (No-MCP Edition)

Een lichtgewicht, productiegericht AI-framework voor DevOps Engineers die werken met **GitHub Copilot** (bijv. $100/maand creditbudget) in een omgeving waar **MCP-servers niet zijn toegestaan**.

## Architectuur in één oogopslag

```text
                    ┌─────────────────────────────────────────┐
                    │   GitHub Copilot + Slimme Modellen      │
                    │  (.github/copilot-instructions.md)      │
                    └────────────────────┬────────────────────┘
                                         │ delegeert gericht
                ┌────────────────────────┼────────────────────────┐
                ▼                        ▼                        ▼
      ┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
      │    Subagents     │     │  Korte Skills    │     │ Policy & Hooks   │
      │ .github/agents/  │     │ .github/skills/  │     │ policies/ hooks/ │
      │ - orchestrator   │     │ - jira-read-write│     │ - evidence-policy│
      │ - story-writer   │     │ - bamboo-check   │     │ - verify_evidence│
      │ - story-executor │     │ - confluence-sync│     │   (Stop Gate)    │
      │ - code-reviewer  │     │ - rancher-k8s    │     └────────┬─────────┘
      │ - platform-ops   │     │ - python-lint    │              │ verifieert
      └────────┬─────────┘     └────────┬─────────┘              ▼
               └──────────────┬─────────┘             .evidence/evidence_log.jsonl
                              ▼                                  ▲
                 ┌─────────────────────────┐                     │ schrijft bewijs
                 │   Lokale CLI-Tools      ├─────────────────────┘
                 │        ./tools/         │
                 │ Jira | Bamboo | Confl.  │  <-- GEEN MCP, GEEN tool-generatie,
                 │ Rancher/K8s | Quality   │      compacte JSON-filtering!
                 └─────────────────────────┘
```

## Waarom dit werkt (en credits bespaart)
1. **Geen MCP nodig**: Lokale Python CLI-wrappers praten direct met interne REST API's (Jira, Bamboo, Confluence, Rancher) of `kubectl`. De LLM hoeft nooit zelf connectiescripts te verzinnen.
2. **Korte specialistische skills**: Elke skill is < 40 regels. De agent laadt alleen wat voor de huidige deeltaak nodig is.
3. **Subagents met schone context**: Story-schrijven, uitvoeren, reviewen en platform-ops hebben een eigen afgebakende rol.
4. **No Evidence, No Done (Policy + Stop Hook)**: Elke tool-uitvoer schrijft een tijdgestempeld bewijsstuk naar `.evidence/evidence_log.jsonl`. De stop-hook (`hooks/verify_evidence.py`) blokkeert afronding (exit code `2`) zolang vereiste checks uit `policies/evidence-policy.yaml` ontbreken of falen.

## Snelstart (Zero Dependencies — Python 3.10+)

### 1. Live Podium-Demo draaien (GitHub-native, zonder Atlassian nodig!)
**100% offline (`DEMO_MODE=true`):**
```bash
python3 demo_runner_github.py
```
**Live tegen echte GitHub Issues & GitHub Actions (via `gh` CLI):**
```bash
python3 demo_runner_github.py --live --issue 2
```
**Liever de Enterprise/Atlassian-referentie (Jira + Bamboo + Confluence + Rancher, offline)?**
```bash
python3 demo_runner.py
```

### 2. Losse tools en policy gate testen
```bash
# Test een kapot Kubernetes manifest (faalt deterministisch op ADR-301)
python3 tools/quality_cli.py validate-k8s --file k8s/deployment-broken-demo.yaml --no-evidence

# Test het goede Kubernetes manifest (PASS)
python3 tools/quality_cli.py validate-k8s --file k8s/deployment.yaml

# Bekijk compacte foutregels uit een gefaalde GitHub Actions run
python3 tools/github_actions_cli.py logs --run-id 52291855600 --errors-only
```

### 3. Overschakelen naar echte interne systemen
Kopieer `.env.example` naar `.env`, zet `DEMO_MODE=false` en vul jouw eigen tokens en interne URL's in voor Jira, Bamboo, Confluence en Rancher.

### 4. Pushen naar jouw GitHub-repository (`dajoen/agentic-engineering-`)
**macOS / Linux / Git Bash:**
```bash
bash scripts/push_to_github.sh
```
**Windows PowerShell:**
```powershell
.\scripts\push_to_github.ps1
```

## Ondersteunde DevOps Workflows
- **GitHub-native (direct demo-baar zonder Atlassian)**: GitHub Issues (`github_issues_cli.py`), GitHub Actions (`github_actions_cli.py`), lokale ADR's in Git (`docs_cli.py`) én CI PR Gate (`.github/workflows/ci.yml`)
- **Enterprise / Atlassian**: Jira (`jira_cli.py`), Bamboo (`bamboo_cli.py`), Confluence (`confluence_cli.py`)
- **Rancher & Kubernetes**: Clusters, workloads en pods inspecteren (`rancher_k8s_cli.py`), gestructureerde YAML manifest-validatie (`quality_cli.py`)
- **Kwaliteit & Review**: Python linten, unit tests draaien, workspace-gekoppelde Evidence Policy Gate (`hooks/verify_evidence.py`)
