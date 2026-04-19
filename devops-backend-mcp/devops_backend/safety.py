"""Safety policy helpers for MVP action tools."""

from __future__ import annotations

from devops_backend.contracts import SafetyTier
from devops_backend.errors import DevOpsBackendError


class SafetyPolicyError(DevOpsBackendError):
    """Raised when an action violates the configured safety policy."""


MVP_ALLOWED_ACTIONS = frozenset({"scale_deployment", "rollout_undo"})
POST_MVP_ACTIONS = frozenset({"ssm_command"})


def require_explicit_target(cluster: str, namespace: str, resource_name: str) -> None:
    """Reject actions that do not specify an explicit target."""

    if not cluster or not namespace or not resource_name:
        raise SafetyPolicyError(
            error_code="TARGET_REQUIRED",
            reason="target_missing",
            summary="cluster, namespace, and resource_name are required for action tools.",
        )


def ensure_mvp_action_allowed(action_type: str) -> None:
    """Ensure the requested action is in the current MVP allowlist."""

    if action_type not in MVP_ALLOWED_ACTIONS:
        raise SafetyPolicyError(
            error_code="ACTION_NOT_ALLOWED",
            reason="action_not_in_mvp_allowlist",
            summary=f"{action_type} is not enabled in the MVP safety policy.",
        )


def risk_level_for_action(action_type: str) -> SafetyTier:
    """Map an action to its configured safety tier."""

    if action_type == "scale_deployment":
        return SafetyTier.CAUTIOUS
    if action_type == "rollout_undo":
        return SafetyTier.DANGEROUS
    return SafetyTier.DANGEROUS

