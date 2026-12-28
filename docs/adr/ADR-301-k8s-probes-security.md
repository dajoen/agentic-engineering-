# ADR-301: Kubernetes Probes, Resource Limits & Security Baseline

- **ID:** ADR-301
- **Status:** Accepted
- **Scope:** All production workloads on Kubernetes / Rancher

## Decision

Every production workload must deterministically satisfy the following baseline before deployment or merge is permitted:

1. **Health & Readiness probes**: Implement `/healthz` (`livenessProbe`) and `/readyz` (`readinessProbe`).
2. **Resource governance**: Configure both `resources.requests` and `resources.limits` on every container.
3. **Least-privilege container security**: Set `securityContext.runAsNonRoot: true` (and never override it to `false` at the container level).
4. **Immutable image tags**: Never use `:latest` or an untagged image; always pin a specific release tag or `@sha256:` digest.

## Verification

Automatically enforced via `python3 tools/quality_cli.py validate-k8s --file <manifest>` and the Evidence Policy Gate (`hooks/verify_evidence.py`).
