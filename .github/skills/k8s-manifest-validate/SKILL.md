---
name: k8s-manifest-validate
description: Validate Kubernetes YAML manifests for syntax, probes, resource limits, pinned tags, and non-root security.
---

# Skill: Kubernetes Manifest Validate

## Command
- **Validate manifest**:
  `python3 tools/quality_cli.py validate-k8s --file k8s/deployment.yaml`

## Checks
- Valid YAML syntax + required K8s fields (`apiVersion`, `kind`, `metadata.name`, `spec`)
- Per container: `resources.requests` and `resources.limits` present
- Per container: `livenessProbe` and `readinessProbe` configured
- `securityContext.runAsNonRoot: true` effectively enabled per container
- No `:latest` or untagged container image (always pin a release tag or `@sha256:` digest)
