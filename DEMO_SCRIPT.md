# Podium Draaiboek — Live Demo (3-5 minuten)

Gebruik dit draaiboek tijdens je presentatie voor een vlekkeloze live demo (werkt volledig offline, geen VPN of live tokens nodig).

## Voorbereiding (1 minuut voor de talk)
1. Open een terminal in de root van de repository (bijv. `presentatie-ai`).
2. Zorg voor een groot lettertype (16-18pt) zodat de zaal mee kan lezen.
3. Open eventueel `.github/copilot-instructions.md` en `policies/evidence-policy.yaml` alvast in twee tabbladen in VS Code.
4. Tip: `demo_runner.py` schrijft demo-mutaties naar `.evidence/demo_state/`, dus je kunt onbeperkt oefenen zonder `demo_data/` in Git te vervuilen.

## Demo-stappen op het podium

### 1. Laat de structuur zien (30 sec)
- Open `.github/agents/` en `.github/skills/`: *"Kijk hoe klein en gericht elke skill is — nog geen 30 regels. Dat kost bijna geen context-tokens."*
- Open `policies/evidence-policy.yaml`: *"Hier definiëren we wat 'klaar' betekent. Geen gevoel, maar harde bewijsregels."*

### 2. Draai de volledige end-to-end demo (90 sec)
```bash
python3 demo_runner.py
```
Vertel erbij wat de zaal ziet:
- **Stap 1 (Rood / BLOCKED)**: De agent probeert te stoppen zonder bewijs -> de stop-hook blokkeert direct en vertelt exact welke checks ontbreken.
- **Stap 2 (Lokaal gereedschap)**: Jira, Confluence, Rancher, Python lint, unittest, K8s-validatie en Bamboo draaien via lokale CLI's — **geen MCP**, geen gegenereerde wegwerpscripts, alleen compacte JSON naar de LLM.
- **Stap 3 (Groen / PASS)**: De stop-hook ziet nu alle 6 bewijsstukken en geeft groen licht.

### 3. Bonus: Laat zien hoe een slecht manifest wordt gevangen (45 sec)
```bash
python3 tools/quality_cli.py validate-k8s --file k8s/deployment-broken-demo.yaml
```
*"Zelfs als een LLM vergeet om `readinessProbe` of `runAsNonRoot` toe te voegen of `:latest` gebruikt, vangt onze lokale validator dit deterministisch op — zonder extra dure LLM-iteraties."*

### 4. Bonus: Tokenbesparing bij Bamboo-logs (30 sec)
```bash
python3 tools/bamboo_cli.py logs --build DEVOPS-LEGACY-41 --errors-only
```
*"In plaats van 10.000 regels Bamboo-log naar Copilot te sturen en door je $100 credits heen te branden, filtert onze lokale CLI direct de 3 relevante foutregels eruit."*
