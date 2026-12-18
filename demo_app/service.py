"""Voorbeeld DevOps microservice (zero-dependency) voor de DEVOPS-142 demo."""


class DeployGuardService:
    """Beheert health/readiness status voor Kubernetes probes."""

    def __init__(self, db_connected: bool = True, rancher_reachable: bool = True):
        self.db_connected = db_connected
        self.rancher_reachable = rancher_reachable

    def healthz(self) -> tuple[int, dict]:
        """Liveness probe: geeft aan of het proces zelf gezond is."""
        return 200, {"status": "alive"}

    def readyz(self) -> tuple[int, dict]:
        """Readiness probe: geeft alleen 200 als alle keten-dependencies klaar zijn."""
        if self.db_connected and self.rancher_reachable:
            return 200, {"status": "ready", "dependencies": {"db": "up", "rancher": "up"}}
        return 503, {
            "status": "not_ready",
            "dependencies": {
                "db": "up" if self.db_connected else "down",
                "rancher": "up" if self.rancher_reachable else "down",
            },
        }
