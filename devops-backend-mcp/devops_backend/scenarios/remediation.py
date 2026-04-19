"""Remediation scenario helpers."""

from __future__ import annotations

import datetime as dt
from typing import Any, Callable

from devops_backend import approvals, safety
from devops_backend.contracts import SafetyTier, ValidatedTarget
from devops_backend.errors import DevOpsBackendError
from devops_backend.kubernetes import auth as k8s_auth
from devops_backend.kubernetes import rollouts


def _result(
    *,
    status: str,
    summary: str,
    risk_level: SafetyTier | None,
    evidence: list[dict[str, Any]] | None = None,
    recommended_next_steps: list[str] | None = None,
    requires_confirmation: bool = False,
    metadata: dict[str, Any] | None = None,
    error_code: str | None = None,
    reason: str | None = None,
    approval_token: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": status,
        "summary": summary,
        "risk_level": risk_level.value if risk_level is not None else None,
        "evidence": evidence or [],
        "recommended_next_steps": recommended_next_steps or [],
        "requires_confirmation": requires_confirmation,
        "metadata": metadata or {},
    }
    if error_code is not None:
        payload["error_code"] = error_code
    if reason is not None:
        payload["reason"] = reason
    if approval_token is not None:
        payload["approval_token"] = approval_token
    return payload


def _validated_target(cluster: str, namespace: str, resource_name: str) -> ValidatedTarget:
    safety.require_explicit_target(cluster, namespace, resource_name)
    return ValidatedTarget(
        cluster=cluster,
        namespace=namespace,
        resource_name=resource_name,
    )


def _provider_factory_or_default(provider_factory: Callable[[str], Any] | None) -> Callable[[str], Any]:
    return provider_factory or k8s_auth.build_kubernetes_provider


def _provider_error_result(exc: Exception) -> dict[str, Any]:
    return _result(
        status="error",
        summary=str(exc),
        risk_level=None,
        error_code="KUBERNETES_PROVIDER_UNAVAILABLE",
        reason="provider_unavailable",
    )


def _revision_error(reason: str) -> dict[str, Any]:
    return _result(
        status="error",
        summary="Rollback revision could not be selected from rollout history.",
        risk_level=None,
        error_code="ROLLBACK_REVISION_UNAVAILABLE",
        reason=reason,
    )


def plan_rollout_undo(
    cluster: str,
    namespace: str,
    resource_name: str,
    revision: int | None = None,
    now: dt.datetime | None = None,
    provider_factory: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Prepare a rollout undo action and issue an approval token."""

    try:
        safety.ensure_mvp_action_allowed("rollout_undo")
        target = _validated_target(cluster, namespace, resource_name)
    except DevOpsBackendError as exc:
        return _result(
            status="error",
            summary=exc.summary,
            risk_level=None,
            error_code=exc.error_code,
            reason=exc.reason,
        )

    try:
        provider = _provider_factory_or_default(provider_factory)(cluster)
        rollout_history = provider.list_rollout_history(namespace=namespace, deployment=resource_name)
    except Exception as exc:
        return _provider_error_result(exc)

    selected_revision, revision_error = rollouts.select_rollback_revision(
        rollout_history,
        requested_revision=revision,
    )
    if selected_revision is None:
        return _revision_error(revision_error or "unknown")

    risk_level = safety.risk_level_for_action("rollout_undo")
    token = approvals.issue_approval_token(
        validated_target=target,
        action_type="rollout_undo",
        normalized_params={"revision": selected_revision},
        risk_level=risk_level,
        now=now,
    )
    serialized_token = token.model_dump(mode="json")

    return _result(
        status="ok",
        summary=(
            f"Rollback plan is validated from current revision to revision {selected_revision}. "
            "Approval token is ready for execute_* validation."
        ),
        risk_level=risk_level,
        evidence=[
            {
                "source": "remediation_plan",
                "kind": "validated_target",
                "resource": resource_name,
                "details": {
                    "cluster": cluster,
                    "namespace": namespace,
                    "revision": selected_revision,
                },
            },
            {
                "source": "kubernetes",
                "kind": "rollout_history",
                "resource": resource_name,
                "details": {"entries": rollout_history},
            },
        ],
        recommended_next_steps=[
            "Present the validated target and impact summary to the user.",
            "Call execute_rollout_undo with the approval token only after approval.",
        ],
        requires_confirmation=True,
        approval_token=serialized_token,
        metadata={
            "validated_target": target.model_dump(mode="json"),
            "selected_revision": selected_revision,
            "rollout_history": rollout_history,
        },
    )


def plan_scale_deployment(
    cluster: str,
    namespace: str,
    resource_name: str,
    replicas: int,
    now: dt.datetime | None = None,
    provider_factory: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Prepare a deployment scale action and issue an approval token."""

    try:
        safety.ensure_mvp_action_allowed("scale_deployment")
        target = _validated_target(cluster, namespace, resource_name)
    except DevOpsBackendError as exc:
        return _result(
            status="error",
            summary=exc.summary,
            risk_level=None,
            error_code=exc.error_code,
            reason=exc.reason,
        )

    try:
        provider = _provider_factory_or_default(provider_factory)(cluster)
        current_rollout = provider.get_deployment_rollout(
            namespace=namespace,
            deployment=resource_name,
        )
    except Exception as exc:
        return _provider_error_result(exc)

    risk_level = safety.risk_level_for_action("scale_deployment")
    token = approvals.issue_approval_token(
        validated_target=target,
        action_type="scale_deployment",
        normalized_params={"replicas": replicas},
        risk_level=risk_level,
        now=now,
    )

    return _result(
        status="ok",
        summary=(
            f"Scale plan is validated from {current_rollout['desired_replicas']} to {replicas} "
            f"replicas for {resource_name}."
        ),
        risk_level=risk_level,
        evidence=[
            {
                "source": "remediation_plan",
                "kind": "validated_target",
                "resource": resource_name,
                "details": {
                    "cluster": cluster,
                    "namespace": namespace,
                    "replicas": replicas,
                },
            },
            {
                "source": "kubernetes",
                "kind": "rollout_status",
                "resource": resource_name,
                "details": current_rollout,
            },
        ],
        recommended_next_steps=[
            "Present the validated scale target and intended replica count to the user.",
            "Call execute_scale_deployment with the approval token only after approval.",
        ],
        requires_confirmation=True,
        approval_token=token.model_dump(mode="json"),
        metadata={
            "validated_target": target.model_dump(mode="json"),
            "current_rollout": current_rollout,
        },
    )


def execute_rollout_undo(
    cluster: str,
    namespace: str,
    resource_name: str,
    approval_token: dict[str, Any],
    revision: int | None = None,
    now: dt.datetime | None = None,
    provider_factory: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Validate approval for rollout undo and return the execution placeholder."""

    try:
        safety.ensure_mvp_action_allowed("rollout_undo")
        target = _validated_target(cluster, namespace, resource_name)
        approvals.validate_approval_token(
            token=approval_token,
            validated_target=target,
            action_type="rollout_undo",
            normalized_params={"revision": revision},
            now=now,
        )
    except DevOpsBackendError as exc:
        return _result(
            status="error",
            summary=exc.summary,
            risk_level=None,
            error_code=exc.error_code,
            reason=exc.reason,
        )

    try:
        provider = _provider_factory_or_default(provider_factory)(cluster)
        rollout_result = provider.rollout_undo(
            namespace=namespace,
            deployment=resource_name,
            revision=revision if revision is not None else 0,
        )
    except Exception as exc:
        return _provider_error_result(exc)

    return _result(
        status="ok",
        summary=(
            f"Rollback to revision {rollout_result['target_revision']} executed for "
            f"{resource_name}. Current availability is "
            f"{rollout_result['available_replicas']}/{rollout_result['desired_replicas']}."
        ),
        risk_level=SafetyTier.DANGEROUS,
        evidence=[
            {
                "source": "kubernetes",
                "kind": "rollout_undo_result",
                "resource": resource_name,
                "details": rollout_result,
            }
        ],
        recommended_next_steps=[
            "Monitor deployment events and pod readiness after rollback.",
        ],
        requires_confirmation=False,
        metadata={"applied_revision": rollout_result["target_revision"]},
    )


def execute_scale_deployment(
    cluster: str,
    namespace: str,
    resource_name: str,
    replicas: int,
    approval_token: dict[str, Any],
    now: dt.datetime | None = None,
    provider_factory: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Validate approval for scale deployment and return the execution placeholder."""

    try:
        safety.ensure_mvp_action_allowed("scale_deployment")
        target = _validated_target(cluster, namespace, resource_name)
        approvals.validate_approval_token(
            token=approval_token,
            validated_target=target,
            action_type="scale_deployment",
            normalized_params={"replicas": replicas},
            now=now,
        )
    except DevOpsBackendError as exc:
        return _result(
            status="error",
            summary=exc.summary,
            risk_level=None,
            error_code=exc.error_code,
            reason=exc.reason,
        )

    try:
        provider = _provider_factory_or_default(provider_factory)(cluster)
        rollout_result = provider.scale_deployment(
            namespace=namespace,
            deployment=resource_name,
            replicas=replicas,
        )
    except Exception as exc:
        return _provider_error_result(exc)

    return _result(
        status="ok",
        summary=(
            f"Scaled {resource_name} to {replicas} replicas. Current availability is "
            f"{rollout_result['available_replicas']}/{rollout_result['desired_replicas']}."
        ),
        risk_level=SafetyTier.CAUTIOUS,
        evidence=[
            {
                "source": "kubernetes",
                "kind": "scale_result",
                "resource": resource_name,
                "details": rollout_result,
            }
        ],
        recommended_next_steps=[
            "Monitor rollout status and pod readiness after scaling.",
        ],
        requires_confirmation=False,
        metadata={"applied_replicas": rollout_result["desired_replicas"]},
    )
