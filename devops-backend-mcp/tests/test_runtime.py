import datetime as dt
from pathlib import Path
import tempfile
import unittest

from devops_backend.scenarios import runtime


CATALOG_YAML = """\
environment_aliases:
  prod: prod
  production: prod
  live: prod
services:
  frontend:
    aliases:
      - frontend-app
    environments:
      prod:
        kubernetes:
          cluster: prod-eks
          namespace: web
          deployment: frontend
        github:
          repository: acme/frontend
          workflow: deploy.yml
"""


class RuntimeScenarioTests(unittest.TestCase):
    def test_collect_runtime_incident_snapshot_resolves_catalog_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            catalog_path = Path(temp_dir) / "service-catalog.yaml"
            catalog_path.write_text(CATALOG_YAML, encoding="utf-8")

            result = runtime.collect_runtime_incident_snapshot(
                service="frontend-app",
                environment="production",
                catalog_path=str(catalog_path),
            )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["metadata"]["resolved_identity"]["logical_service"], "frontend")
        evidence_kinds = {item["kind"] for item in result["evidence"]}
        self.assertIn("kubernetes_target", evidence_kinds)

    def test_resolve_service_identity_tool_returns_structured_error_for_unknown_service(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            catalog_path = Path(temp_dir) / "service-catalog.yaml"
            catalog_path.write_text(CATALOG_YAML, encoding="utf-8")

            result = runtime.resolve_service_identity_tool(
                service_name="frontnd",
                environment="prod",
                catalog_path=str(catalog_path),
            )

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error_code"], "SERVICE_IDENTITY_NOT_FOUND")
        self.assertIn("frontend", result["metadata"]["suggestions"])


if __name__ == "__main__":
    unittest.main()

