from pathlib import Path
import tempfile
import unittest

from devops_backend.scenarios import runtime


CATALOG_YAML = """\
environment_aliases:
  prod: prod
services:
  frontend:
    environments:
      prod:
        kubernetes:
          cluster: prod-eks
          namespace: web
          deployment: frontend
"""


class RuntimeInvestigationTests(unittest.TestCase):
    def test_investigate_high_cpu_pods_returns_real_summary_from_provider(self) -> None:
        class FakeProvider:
            def get_deployment_rollout(self, namespace: str, deployment: str) -> dict:
                return {
                    "name": deployment,
                    "namespace": namespace,
                    "desired_replicas": 3,
                    "available_replicas": 2,
                    "updated_replicas": 3,
                    "unavailable_replicas": 1,
                    "selector": "app=frontend",
                    "conditions": [{"type": "Available", "status": "False"}],
                }

            def list_pods(self, namespace: str, deployment: str) -> list[dict]:
                return [
                    {
                        "name": "frontend-abc",
                        "phase": "Running",
                        "cpu_millicores": 850,
                        "restarts": 1,
                        "ready_containers": 2,
                        "total_containers": 2,
                    },
                    {
                        "name": "frontend-def",
                        "phase": "Running",
                        "cpu_millicores": 610,
                        "restarts": 0,
                        "ready_containers": 2,
                        "total_containers": 2,
                    },
                ]

            def list_events(self, namespace: str, deployment: str) -> list[dict]:
                return [
                    {
                        "reason": "Unhealthy",
                        "message": "Readiness probe failed",
                        "type": "Warning",
                        "count": 3,
                    }
                ]

        with tempfile.TemporaryDirectory() as temp_dir:
            catalog_path = Path(temp_dir) / "service-catalog.yaml"
            catalog_path.write_text(CATALOG_YAML, encoding="utf-8")

            result = runtime.investigate_high_cpu_pods(
                service="frontend",
                environment="prod",
                catalog_path=str(catalog_path),
                provider_factory=lambda cluster: FakeProvider(),
            )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["metadata"]["resolved_identity"]["kubernetes"]["deployment"], "frontend")
        evidence_kinds = {item["kind"] for item in result["evidence"]}
        self.assertIn("investigation_target", evidence_kinds)
        self.assertIn("pod_cpu", evidence_kinds)
        self.assertIn("k8s_event", evidence_kinds)
        self.assertIn("850m", result["summary"])

    def test_investigate_deployment_rollout_returns_real_summary_from_provider(self) -> None:
        class FakeProvider:
            def get_deployment_rollout(self, namespace: str, deployment: str) -> dict:
                return {
                    "name": deployment,
                    "namespace": namespace,
                    "desired_replicas": 4,
                    "available_replicas": 3,
                    "updated_replicas": 4,
                    "unavailable_replicas": 1,
                    "selector": "app=frontend",
                    "conditions": [{"type": "Progressing", "status": "True"}],
                }

            def list_pods(self, namespace: str, deployment: str) -> list[dict]:
                return [
                    {
                        "name": "frontend-abc",
                        "phase": "Running",
                        "cpu_millicores": 400,
                        "restarts": 0,
                        "ready_containers": 2,
                        "total_containers": 2,
                    }
                ]

            def list_events(self, namespace: str, deployment: str) -> list[dict]:
                return [
                    {
                        "reason": "ScalingReplicaSet",
                        "message": "Scaled up replica set frontend-123 to 4",
                        "type": "Normal",
                        "count": 1,
                    }
                ]

        with tempfile.TemporaryDirectory() as temp_dir:
            catalog_path = Path(temp_dir) / "service-catalog.yaml"
            catalog_path.write_text(CATALOG_YAML, encoding="utf-8")

            result = runtime.investigate_deployment_rollout(
                service="frontend",
                environment="prod",
                catalog_path=str(catalog_path),
                provider_factory=lambda cluster: FakeProvider(),
            )

        self.assertEqual(result["status"], "ok")
        evidence_kinds = {item["kind"] for item in result["evidence"]}
        self.assertIn("rollout_status", evidence_kinds)
        self.assertIn("k8s_event", evidence_kinds)
        self.assertIn("3/4", result["summary"])


if __name__ == "__main__":
    unittest.main()
