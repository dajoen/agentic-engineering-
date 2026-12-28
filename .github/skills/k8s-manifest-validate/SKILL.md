---
name: k8s-manifest-validate
description: Valideer Kubernetes YAML manifests op structuur, probes, resource limits en non-root security.
---

# Skill: Kubernetes Manifest Validate

## Commando
- **Manifest valideren**:
  `python3 tools/quality_cli.py validate-k8s --file k8s/deployment.yaml`

## Controles
- Geldige YAML-syntax + vereiste K8s velden (`apiVersion`, `kind`, `metadata.name`, `spec`)
- Per container: `resources.requests` en `resources.limits` aanwezig
- Per container: `livenessProbe` en `readinessProbe` geconfigureerd
- `securityContext.runAsNonRoot: true` effectief actief per container
- Geen `:latest` of ontbrekende container image tag (pin altijd een tag of `@sha256:` digest)
