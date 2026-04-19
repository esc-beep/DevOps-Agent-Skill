from pathlib import Path
import tempfile
import unittest

from devops_backend import identity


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


class ServiceIdentityTests(unittest.TestCase):
    def test_resolve_identity_supports_service_and_environment_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            catalog_path = Path(temp_dir) / "service-catalog.yaml"
            catalog_path.write_text(CATALOG_YAML, encoding="utf-8")

            catalog = identity.load_service_catalog(catalog_path)
            result = identity.resolve_service_identity(
                catalog=catalog,
                service_name="frontend-app",
                environment="production",
            )

        self.assertIsNotNone(result.resolved)
        self.assertEqual(result.resolved.logical_service, "frontend")
        self.assertEqual(result.resolved.environment, "prod")
        self.assertEqual(result.resolved.kubernetes.namespace, "web")

    def test_resolve_identity_returns_suggestions_without_auto_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            catalog_path = Path(temp_dir) / "service-catalog.yaml"
            catalog_path.write_text(CATALOG_YAML, encoding="utf-8")

            catalog = identity.load_service_catalog(catalog_path)
            result = identity.resolve_service_identity(
                catalog=catalog,
                service_name="frontnd",
                environment="prod",
            )

        self.assertIsNone(result.resolved)
        self.assertIn("frontend", result.suggestions)
        self.assertEqual(result.reason, "service_not_found")


if __name__ == "__main__":
    unittest.main()

