"""Deployment investigation helpers."""

from __future__ import annotations

from typing import Any


def summarize_rollout(
    provider: Any,
    *,
    namespace: str,
    deployment: str,
) -> dict[str, Any]:
    """Collect rollout state for a deployment from the provider."""

    rollout = provider.get_deployment_rollout(namespace=namespace, deployment=deployment)
    summary = (
        f"Rollout status is {rollout['available_replicas']}/{rollout['desired_replicas']} "
        f"available with {rollout['updated_replicas']} updated replicas."
    )
    evidence = [
        {
            "source": "kubernetes",
            "kind": "rollout_status",
            "resource": rollout["name"],
            "details": rollout,
        }
    ]
    return {"summary": summary, "evidence": evidence}
