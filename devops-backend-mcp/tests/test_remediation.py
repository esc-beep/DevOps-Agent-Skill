import datetime as dt
import unittest

from devops_backend.scenarios import remediation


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

    def scale_deployment(self, namespace: str, deployment: str, replicas: int) -> dict:
        return {
            "name": deployment,
            "namespace": namespace,
            "desired_replicas": replicas,
            "available_replicas": replicas,
            "updated_replicas": replicas,
            "unavailable_replicas": 0,
            "selector": "app=frontend",
            "conditions": [{"type": "Available", "status": "True"}],
        }

    def list_rollout_history(self, namespace: str, deployment: str) -> list[dict]:
        return [
            {"revision": 12, "replicas": 3, "images": ["frontend:v12"], "current": True},
            {"revision": 11, "replicas": 3, "images": ["frontend:v11"], "current": False},
            {"revision": 10, "replicas": 3, "images": ["frontend:v10"], "current": False},
        ]

    def rollout_undo(self, namespace: str, deployment: str, revision: int) -> dict:
        return {
            "name": deployment,
            "namespace": namespace,
            "target_revision": revision,
            "desired_replicas": 3,
            "available_replicas": 3,
            "updated_replicas": 3,
            "unavailable_replicas": 0,
        }


class RemediationScenarioTests(unittest.TestCase):
    def test_plan_scale_deployment_returns_approval_token(self) -> None:
        now = dt.datetime(2026, 4, 19, 12, 0, tzinfo=dt.timezone.utc)

        result = remediation.plan_scale_deployment(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            replicas=5,
            now=now,
            provider_factory=lambda cluster: FakeProvider(),
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["risk_level"], "TIER_1")
        self.assertEqual(result["approval_token"]["validated_target"]["resource_name"], "frontend")
        self.assertIn("3 to 5", result["summary"])

    def test_plan_rollout_undo_returns_approval_token(self) -> None:
        now = dt.datetime(2026, 4, 19, 12, 0, tzinfo=dt.timezone.utc)

        result = remediation.plan_rollout_undo(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            revision=None,
            now=now,
            provider_factory=lambda cluster: FakeProvider(),
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["risk_level"], "TIER_2")
        self.assertTrue(result["requires_confirmation"])
        self.assertEqual(result["approval_token"]["validated_target"]["namespace"], "web")
        self.assertEqual(result["approval_token"]["expires_at"], "2026-04-19T12:05:00Z")
        self.assertEqual(result["metadata"]["selected_revision"], 11)

    def test_execute_rollout_undo_rejects_invalid_token(self) -> None:
        now = dt.datetime(2026, 4, 19, 12, 0, tzinfo=dt.timezone.utc)
        plan_result = remediation.plan_rollout_undo(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            revision=12,
            now=now,
            provider_factory=lambda cluster: FakeProvider(),
        )

        result = remediation.execute_rollout_undo(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            approval_token=plan_result["approval_token"],
            revision=13,
            now=now + dt.timedelta(minutes=1),
            provider_factory=lambda cluster: FakeProvider(),
        )

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error_code"], "APPROVAL_TOKEN_INVALID")
        self.assertEqual(result["reason"], "action_hash_mismatch")

    def test_execute_rollout_undo_applies_provider_result(self) -> None:
        now = dt.datetime(2026, 4, 19, 12, 0, tzinfo=dt.timezone.utc)
        plan_result = remediation.plan_rollout_undo(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            revision=11,
            now=now,
            provider_factory=lambda cluster: FakeProvider(),
        )

        result = remediation.execute_rollout_undo(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            approval_token=plan_result["approval_token"],
            revision=11,
            now=now + dt.timedelta(minutes=1),
            provider_factory=lambda cluster: FakeProvider(),
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["risk_level"], "TIER_2")
        self.assertEqual(result["metadata"]["applied_revision"], 11)
        self.assertIn("revision 11", result["summary"])

    def test_execute_scale_deployment_rejects_missing_target(self) -> None:
        result = remediation.execute_scale_deployment(
            cluster="prod-eks",
            namespace="",
            resource_name="frontend",
            replicas=3,
            approval_token={},
            provider_factory=lambda cluster: FakeProvider(),
        )

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error_code"], "TARGET_REQUIRED")

    def test_execute_scale_deployment_applies_provider_result(self) -> None:
        now = dt.datetime(2026, 4, 19, 12, 0, tzinfo=dt.timezone.utc)
        plan_result = remediation.plan_scale_deployment(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            replicas=5,
            now=now,
            provider_factory=lambda cluster: FakeProvider(),
        )

        result = remediation.execute_scale_deployment(
            cluster="prod-eks",
            namespace="web",
            resource_name="frontend",
            replicas=5,
            approval_token=plan_result["approval_token"],
            now=now + dt.timedelta(minutes=1),
            provider_factory=lambda cluster: FakeProvider(),
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["risk_level"], "TIER_1")
        self.assertIn("5 replicas", result["summary"])


if __name__ == "__main__":
    unittest.main()
