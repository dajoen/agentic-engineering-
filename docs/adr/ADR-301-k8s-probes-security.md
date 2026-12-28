# ADR-301: Kubernetes Probes, Resource Limits & Security Baseline

- **ID:** ADR-301
- **Status:** Accepted
- **Scope:** Alle productie-workloads op Kubernetes / Rancher

## Besluit

Elke productie-workload moet deterministisch voldoen aan de volgende baseline voordat deployment of merge wordt toegestaan:

1. **Health & Readiness probes**: Implementeer `/healthz` (`livenessProbe`) en `/readyz` (`readinessProbe`).
2. **Resource governance**: Configureer zowel `resources.requests` als `resources.limits` op elke container.
3. **Least-privilege container security**: Zet `securityContext.runAsNonRoot: true` (en overschrijf dit nooit naar `false` op container-niveau).
4. **Immutable image tags**: Gebruik nooit `:latest` of een ontbrekende image tag; pin altijd een specifieke release-tag of `@sha256:` digest.

## Verificatie

Automatisch afgedwongen via `python3 tools/quality_cli.py validate-k8s --file <manifest>` en de Evidence Policy Gate (`hooks/verify_evidence.py`).
