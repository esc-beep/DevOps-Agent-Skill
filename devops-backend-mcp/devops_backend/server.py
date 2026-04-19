"""MCP server entrypoint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from devops_backend.scenarios import remediation, runtime

try:
    from fastmcp import FastMCP
except ImportError:  # pragma: no cover - exercised via test without dependency.
    FastMCP = None


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Tool registration metadata for the server."""

    name: str
    handler: Callable[..., Any]
    description: str
    annotations: dict[str, Any]


def health_check() -> dict[str, Any]:
    """Return a lightweight health response for the backend skeleton."""

    return {
        "status": "ok",
        "summary": "devops-backend-mcp skeleton is reachable.",
        "risk_level": None,
        "evidence": [],
        "recommended_next_steps": [],
        "requires_confirmation": False,
    }


def collect_runtime_incident_snapshot(service: str, environment: str) -> dict[str, Any]:
    """Expose the runtime snapshot tool without internal-only test hooks."""

    return runtime.collect_runtime_incident_snapshot(
        service=service,
        environment=environment,
    )


def resolve_service_identity(service_name: str, environment: str) -> dict[str, Any]:
    """Expose service identity resolution without internal-only test hooks."""

    return runtime.resolve_service_identity_tool(
        service_name=service_name,
        environment=environment,
    )


def investigate_high_cpu_pods(service: str, environment: str) -> dict[str, Any]:
    """Expose pod investigation without internal-only provider injection."""

    return runtime.investigate_high_cpu_pods(
        service=service,
        environment=environment,
    )


def investigate_deployment_rollout(service: str, environment: str) -> dict[str, Any]:
    """Expose rollout investigation without internal-only provider injection."""

    return runtime.investigate_deployment_rollout(
        service=service,
        environment=environment,
    )


def plan_scale_deployment(
    cluster: str,
    namespace: str,
    resource_name: str,
    replicas: int,
) -> dict[str, Any]:
    """Expose scale planning without internal-only test hooks."""

    return remediation.plan_scale_deployment(
        cluster=cluster,
        namespace=namespace,
        resource_name=resource_name,
        replicas=replicas,
    )


def execute_scale_deployment(
    cluster: str,
    namespace: str,
    resource_name: str,
    replicas: int,
    approval_token: dict[str, Any],
) -> dict[str, Any]:
    """Expose scale execution without internal-only test hooks."""

    return remediation.execute_scale_deployment(
        cluster=cluster,
        namespace=namespace,
        resource_name=resource_name,
        replicas=replicas,
        approval_token=approval_token,
    )


def plan_rollout_undo(
    cluster: str,
    namespace: str,
    resource_name: str,
    revision: int | None = None,
) -> dict[str, Any]:
    """Expose rollback planning without internal-only test hooks."""

    return remediation.plan_rollout_undo(
        cluster=cluster,
        namespace=namespace,
        resource_name=resource_name,
        revision=revision,
    )


def execute_rollout_undo(
    cluster: str,
    namespace: str,
    resource_name: str,
    approval_token: dict[str, Any],
    revision: int | None = None,
) -> dict[str, Any]:
    """Expose rollback execution without internal-only test hooks."""

    return remediation.execute_rollout_undo(
        cluster=cluster,
        namespace=namespace,
        resource_name=resource_name,
        approval_token=approval_token,
        revision=revision,
    )


TOOL_SPECS = (
    ToolSpec(
        name="health_check",
        handler=health_check,
        description="Check whether the backend skeleton is reachable.",
        annotations={"title": "Health Check", "readOnlyHint": True},
    ),
    ToolSpec(
        name="collect_runtime_incident_snapshot",
        handler=collect_runtime_incident_snapshot,
        description="Collect a runtime investigation snapshot for AWS and Kubernetes targets.",
        annotations={"title": "Runtime Incident Snapshot", "readOnlyHint": True},
    ),
    ToolSpec(
        name="resolve_service_identity",
        handler=resolve_service_identity,
        description="Resolve a logical service name against the service catalog.",
        annotations={"title": "Resolve Service Identity", "readOnlyHint": True},
    ),
    ToolSpec(
        name="investigate_high_cpu_pods",
        handler=investigate_high_cpu_pods,
        description="Investigate high CPU pods for a resolved service target.",
        annotations={"title": "Investigate High CPU Pods", "readOnlyHint": True},
    ),
    ToolSpec(
        name="investigate_deployment_rollout",
        handler=investigate_deployment_rollout,
        description="Investigate rollout state for a resolved service target.",
        annotations={"title": "Investigate Deployment Rollout", "readOnlyHint": True},
    ),
    ToolSpec(
        name="plan_scale_deployment",
        handler=plan_scale_deployment,
        description="Prepare a deployment scale action and issue approval metadata.",
        annotations={"title": "Plan Scale Deployment", "readOnlyHint": False},
    ),
    ToolSpec(
        name="execute_scale_deployment",
        handler=execute_scale_deployment,
        description="Execute a previously planned scale deployment action.",
        annotations={"title": "Execute Scale Deployment", "readOnlyHint": False},
    ),
    ToolSpec(
        name="plan_rollout_undo",
        handler=plan_rollout_undo,
        description="Prepare a rollout undo action and issue approval metadata.",
        annotations={"title": "Plan Rollout Undo", "readOnlyHint": False},
    ),
    ToolSpec(
        name="execute_rollout_undo",
        handler=execute_rollout_undo,
        description="Execute a previously planned rollout undo action.",
        annotations={"title": "Execute Rollout Undo", "readOnlyHint": False},
    ),
)


def create_server(server_factory: Callable[[str], Any] | None = None) -> Any:
    """Create the MCP server and register the initial tool skeleton."""

    factory = server_factory
    if factory is None:
        if FastMCP is None:
            raise RuntimeError("fastmcp is required to create the MCP server.")
        factory = FastMCP

    server = factory("devops-backend-mcp")
    for tool_spec in TOOL_SPECS:
        server.tool(
            tool_spec.handler,
            name=tool_spec.name,
            description=tool_spec.description,
            annotations=tool_spec.annotations,
        )
    return server
