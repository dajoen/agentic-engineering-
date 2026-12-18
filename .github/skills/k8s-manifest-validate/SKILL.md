---
name: k8s-manifest-validate
description: Valideer Kubernetes YAML manifests op structuur, probes, resource limits en non-root security.
---

# Skill: Kubernetes Manifest Validate

## Commando
- **Manifest valideren**:
  `python3 tools/quality_cli.py validate-k8s --file k8s/deployment.yaml`

## Controles
- Geldige YAML + vereiste K8s velden (`apiVersion`, `kind`, `metadata.name`, `spec`)
- `resources.requests` en `resources.limits` aanwezig
- `livenessProbe` en `readinessProbe` geconfigureerd
- `securityContext.runAsNonRoot: true` aanwezig
- Geen `:latest` container image tag
