"""Runtime scenario helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from devops_backend import identity
from devops_backend.kubernetes import auth as k8s_auth
from devops_backend.kubernetes import deployments, events, pods


DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parents[3] / "config" / "service-catalog.yaml"
)
ProviderFactory = Callable[[str], Any]


def _ok_result(
    *,
    summary: str,
    evidence: list[dict[str, Any]] | None = None,
    recommended_next_steps: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "status": "ok",
        "summary": summary,
        "risk_level": None,
        "evidence": evidence or [],
        "recommended_next_steps": recommended_next_steps or [],
        "requires_confirmation": False,
        "metadata": metadata or {},
    }


def _error_result(
    *,
    error_code: str,
    reason: str,
    summary: str,
    suggestions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "status": "error",
        "error_code": error_code,
        "reason": reason,
        "summary": summary,
        "risk_level": None,
        "evidence": [],
        "recommended_next_steps": [
            "Use one of the suggested logical service names or update service-catalog.yaml."
        ]
        if suggestions
        else ["Specify the exact logical service and environment."],
        "requires_confirmation": False,
        "metadata": {"suggestions": suggestions or []},
    }


def resolve_service_identity_tool(
    service_name: str,
    environment: str,
    catalog_path: str | None = None,
) -> dict[str, Any]:
    """Resolve a logical service name against the configured service catalog."""

    resolved_catalog = identity.load_service_catalog(catalog_path or DEFAULT_CATALOG_PATH)
    resolution = identity.resolve_service_identity(
        catalog=resolved_catalog,
        service_name=service_name,
        environment=environment,
    )

    if resolution.resolved is None:
        error_code = (
            "SERVICE_ENVIRONMENT_NOT_FOUND"
            if resolution.reason == "environment_not_found"
            else "SERVICE_IDENTITY_NOT_FOUND"
        )
        return _error_result(
            error_code=error_code,
            reason=resolution.reason or "service_not_found",
            summary="Service identity could not be resolved from the configured catalog.",
            suggestions=resolution.suggestions,
        )

    resolved = resolution.resolved.model_dump(mode="json")
    return _ok_result(
        summary=(
            f"Resolved {resolution.resolved.logical_service} in "
            f"{resolution.resolved.environment}."
        ),
        evidence=[
            {
                "source": "service_catalog",
                "kind": "kubernetes_target",
                "resource": resolution.resolved.logical_service,
                "details": resolved["kubernetes"],
            }
        ],
        recommended_next_steps=[
            "Use the resolved Kubernetes target for runtime investigation tools."
        ],
        metadata={"resolved_identity": resolved},
    )


def collect_runtime_incident_snapshot(
    service: str,
    environment: str,
    catalog_path: str | None = None,
) -> dict[str, Any]:
    """Collect a catalog-resolved runtime snapshot placeholder for MVP."""

    resolution_result = resolve_service_identity_tool(
        service_name=service,
        environment=environment,
        catalog_path=catalog_path,
    )
    if resolution_result["status"] != "ok":
        return resolution_result

    resolved = resolution_result["metadata"]["resolved_identity"]
    return _ok_result(
        summary=(
            f"Resolved runtime target for {resolved['logical_service']} in "
            f"{resolved['environment']}. AWS and Kubernetes provider queries are "
            "not wired yet, but the target resolution path is ready."
        ),
        evidence=[
            {
                "source": "service_catalog",
                "kind": "kubernetes_target",
                "resource": resolved["logical_service"],
                "details": resolved["kubernetes"],
            }
        ],
        recommended_next_steps=[
            "Query Kubernetes rollout, pod, and event providers for the resolved target.",
            "Fetch CloudWatch metrics and logs as the next investigation step.",
        ],
        metadata={"resolved_identity": resolved},
    )


def investigate_high_cpu_pods(
    service: str,
    environment: str,
    catalog_path: str | None = None,
    provider_factory: ProviderFactory | None = None,
) -> dict[str, Any]:
    """Investigate the highest CPU pods for a resolved deployment target."""

    resolution_result = resolve_service_identity_tool(
        service_name=service,
        environment=environment,
        catalog_path=catalog_path,
    )
    if resolution_result["status"] != "ok":
        return resolution_result

    resolved = resolution_result["metadata"]["resolved_identity"]
    kubernetes_target = resolved["kubernetes"]

    try:
        provider = (provider_factory or k8s_auth.build_kubernetes_provider)(
            kubernetes_target["cluster"]
        )
    except Exception as exc:
        return _error_result(
            error_code="KUBERNETES_PROVIDER_UNAVAILABLE",
            reason="provider_unavailable",
            summary=str(exc),
        )

    pod_summary = pods.summarize_high_cpu_pods(
        provider,
        namespace=kubernetes_target["namespace"],
        deployment=kubernetes_target["deployment"],
    )
    event_summary = events.summarize_workload_events(
        provider,
        namespace=kubernetes_target["namespace"],
        deployment=kubernetes_target["deployment"],
    )

    return _ok_result(
        summary=pod_summary["summary"],
        evidence=[
            {
                "source": "service_catalog",
                "kind": "investigation_target",
                "resource": resolved["logical_service"],
                "details": kubernetes_target,
            },
            *pod_summary["evidence"],
            *event_summary["evidence"],
        ],
        recommended_next_steps=[
            "Inspect rollout state if high CPU correlates with a recent deployment.",
            "Compare pod CPU evidence with CloudWatch or Datadog metrics.",
        ],
        metadata={"resolved_identity": resolved},
    )


def investigate_deployment_rollout(
    service: str,
    environment: str,
    catalog_path: str | None = None,
    provider_factory: ProviderFactory | None = None,
) -> dict[str, Any]:
    """Investigate rollout state for a resolved deployment target."""

    resolution_result = resolve_service_identity_tool(
        service_name=service,
        environment=environment,
        catalog_path=catalog_path,
    )
    if resolution_result["status"] != "ok":
        return resolution_result

    resolved = resolution_result["metadata"]["resolved_identity"]
    kubernetes_target = resolved["kubernetes"]

    try:
        provider = (provider_factory or k8s_auth.build_kubernetes_provider)(
            kubernetes_target["cluster"]
        )
    except Exception as exc:
        return _error_result(
            error_code="KUBERNETES_PROVIDER_UNAVAILABLE",
            reason="provider_unavailable",
            summary=str(exc),
        )

    rollout_summary = deployments.summarize_rollout(
        provider,
        namespace=kubernetes_target["namespace"],
        deployment=kubernetes_target["deployment"],
    )
    event_summary = events.summarize_workload_events(
        provider,
        namespace=kubernetes_target["namespace"],
        deployment=kubernetes_target["deployment"],
    )

    return _ok_result(
        summary=rollout_summary["summary"],
        evidence=[
            {
                "source": "service_catalog",
                "kind": "investigation_target",
                "resource": resolved["logical_service"],
                "details": kubernetes_target,
            },
            *rollout_summary["evidence"],
            *event_summary["evidence"],
        ],
        recommended_next_steps=[
            "Review recent rollout events and compare with GitHub deployment changes.",
            "If rollout is degraded, evaluate whether rollback planning is appropriate.",
        ],
        metadata={"resolved_identity": resolved},
    )
