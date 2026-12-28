"""Unit tests voor DeployGuardService (DEVOPS-142)."""
import unittest
from demo_app.service import DeployGuardService


class TestDeployGuardService(unittest.TestCase):
    def test_healthz_always_alive(self):
        svc = DeployGuardService(db_connected=False, rancher_reachable=False)
        code, body = svc.healthz()
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "alive")

    def test_readyz_when_dependencies_up(self):
        svc = DeployGuardService(db_connected=True, rancher_reachable=True)
        code, body = svc.readyz()
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ready")

    def test_readyz_when_db_down(self):
        svc = DeployGuardService(db_connected=False, rancher_reachable=True)
        code, body = svc.readyz()
        self.assertEqual(code, 503)
        self.assertEqual(body["status"], "not_ready")
        self.assertEqual(body["dependencies"]["db"], "down")

    def test_readyz_when_rancher_down(self):
        svc = DeployGuardService(db_connected=True, rancher_reachable=False)
        code, body = svc.readyz()
        self.assertEqual(code, 503)
        self.assertEqual(body["status"], "not_ready")
        self.assertEqual(body["dependencies"]["db"], "up")
        self.assertEqual(body["dependencies"]["rancher"], "down")


if __name__ == "__main__":
    unittest.main()
