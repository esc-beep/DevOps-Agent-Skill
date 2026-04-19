import datetime as dt
import unittest

from devops_backend import approvals


class ApprovalTokenTests(unittest.TestCase):
    def test_issue_token_records_hash_and_expiry(self) -> None:
        now = dt.datetime(2026, 4, 19, 0, 0, tzinfo=dt.timezone.utc)

        token = approvals.issue_approval_token(
            validated_target={
                "cluster": "prod-eks",
                "namespace": "frontend",
                "resource_name": "frontend",
            },
            action_type="rollout_undo",
            normalized_params={"revision": 3},
            risk_level="TIER_2",
            now=now,
        )

        self.assertEqual(token.validated_target.cluster, "prod-eks")
        self.assertEqual(token.risk_level, "TIER_2")
        self.assertEqual(token.expires_at, now + dt.timedelta(minutes=5))
        self.assertTrue(token.action_hash)

    def test_validate_token_rejects_expired_token(self) -> None:
        now = dt.datetime(2026, 4, 19, 0, 0, tzinfo=dt.timezone.utc)

        token = approvals.issue_approval_token(
            validated_target={
                "cluster": "prod-eks",
                "namespace": "frontend",
                "resource_name": "frontend",
            },
            action_type="scale_deployment",
            normalized_params={"replicas": 4},
            risk_level="TIER_1",
            now=now,
        )

        with self.assertRaises(approvals.ApprovalValidationError) as exc:
            approvals.validate_approval_token(
                token=token,
                validated_target={
                    "cluster": "prod-eks",
                    "namespace": "frontend",
                    "resource_name": "frontend",
                },
                action_type="scale_deployment",
                normalized_params={"replicas": 4},
                now=now + dt.timedelta(minutes=6),
            )

        self.assertEqual(exc.exception.reason, "token_expired")

    def test_validate_token_rejects_action_hash_mismatch(self) -> None:
        now = dt.datetime(2026, 4, 19, 0, 0, tzinfo=dt.timezone.utc)

        token = approvals.issue_approval_token(
            validated_target={
                "cluster": "prod-eks",
                "namespace": "frontend",
                "resource_name": "frontend",
            },
            action_type="scale_deployment",
            normalized_params={"replicas": 4},
            risk_level="TIER_1",
            now=now,
        )

        with self.assertRaises(approvals.ApprovalValidationError) as exc:
            approvals.validate_approval_token(
                token=token,
                validated_target={
                    "cluster": "prod-eks",
                    "namespace": "frontend",
                    "resource_name": "frontend",
                },
                action_type="scale_deployment",
                normalized_params={"replicas": 7},
                now=now + dt.timedelta(minutes=1),
            )

        self.assertEqual(exc.exception.reason, "action_hash_mismatch")


if __name__ == "__main__":
    unittest.main()

