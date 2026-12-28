# Podium Draaiboek — Live Demo (3-5 minuten, GitHub-Native)

Gebruik dit draaiboek tijdens je presentatie voor een vlekkeloze live demo **zonder Atlassian-omgeving**. Werkt zowel **100% offline** (`DEMO_MODE=true`) als **live op GitHub** (`--live` via `gh` CLI).

## Voorbereiding (1 minuut voor de talk)
1. Open een terminal in de root van de repository (`presentatie-ai`).
2. Zorg voor een groot lettertype (16-18pt) zodat de zaal mee kan lezen.
3. Open eventueel `.github/copilot-instructions.md`, `policies/evidence-policy.yaml` en `.github/workflows/ci.yml` alvast in tabbladen in VS Code.
4. Tip: `demo_runner_github.py` schrijft demo-mutaties naar `.evidence/demo_state/`, dus je kunt onbeperkt oefenen zonder `demo_data/` in Git te vervuilen.

## Demo-stappen op het podium

### 1. Laat de structuur zien (30 sec)
- Open `.github/agents/` en `.github/skills/`: *"Kijk hoe klein en gericht elke skill is — nog geen 30 regels. Dat kost bijna geen context-tokens."*
- Open `policies/evidence-policy.yaml`: *"Hier definiëren we wat 'klaar' betekent. Geen gevoel, maar harde bewijsregels — inclusief workspace-fingerprint."*

### 2. Draai de volledige GitHub-native end-to-end demo (90 sec)
**100% offline (geen internet nodig):**
```bash
python3 demo_runner_github.py
```
**Of live op je eigen GitHub-repository (`dajoen/agentic-engineering-`):**
```bash
python3 demo_runner_github.py --live --issue 2
```
Vertel erbij wat de zaal ziet:
- **Stap 1 (Rood / BLOCKED)**: De agent probeert te stoppen zonder bewijs -> de stop-hook blokkeert direct (exit code `2`) en meldt exact welke 7 checks ontbreken.
- **Stap 2 (Lokaal gereedschap, geen MCP)**: GitHub Issue ophalen, `docs/adr/ADR-301` lezen uit Git, Python lint, unittest, K8s-validatie, GitHub Actions runstatus checken en een **bewijs-comment terugplaatsen op het GitHub Issue** — allemaal compacte JSON naar de LLM.
- **Stap 3 (Groen / PASS)**: De stop-hook ziet nu alle 7 verse, aan de workspace gekoppelde bewijsstukken en geeft groen licht (exit code `0`).

### 3. Bonus: Laat zien hoe een slecht manifest wordt gevangen (45 sec)
```bash
python3 tools/quality_cli.py validate-k8s --file k8s/deployment-broken-demo.yaml --no-evidence
```
*"Zelfs als een LLM vergeet om `readinessProbe` of `runAsNonRoot` toe te voegen of `:latest` gebruikt, vangt onze gestructureerde lokale YAML-validator dit deterministisch op — zonder extra dure LLM-iteraties."*

### 4. Bonus: Tokenbesparing bij GitHub Actions logs + Live CI Gate (45 sec)
```bash
python3 tools/github_actions_cli.py logs --run-id 52291855600 --errors-only
```
*"In plaats van 10.000 regels CI-log naar Copilot te sturen en door je $100 credits heen te branden, filtert onze lokale CLI direct de relevante foutregels eruit."*

Laat desgewenst ook de live GitHub Actions run zien (`.github/workflows/ci.yml`): exact dezelfde `hooks/verify_evidence.py --github-summary` draait daar als PR Quality Gate, inclusief Markdown-bewijstabel en downloadable `.evidence/evidence_log.jsonl` artifact!

> **Enterprise/Atlassian-variant ook aanwezig:** Wil een team Jira + Bamboo + Confluence zien? Draai `python3 demo_runner.py` — exact dezelfde architectuur en policy gate.
