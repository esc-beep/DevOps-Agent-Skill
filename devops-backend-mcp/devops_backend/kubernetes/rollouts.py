"""Rollout remediation helpers."""

from __future__ import annotations

from typing import Any


def revision_number(replica_set: Any) -> int:
    """Extract the deployment revision number from a replica set."""

    annotations = getattr(getattr(replica_set, "metadata", None), "annotations", {}) or {}
    raw_revision = annotations.get("deployment.kubernetes.io/revision", "0")
    return int(raw_revision)


def template_images(replica_set: Any) -> list[str]:
    """Extract container images from a replica set template."""

    containers = getattr(getattr(getattr(replica_set, "spec", None), "template", None), "spec", None)
    containers = getattr(containers, "containers", []) or []
    return [container.image for container in containers]


def build_history_entry(replica_set: Any, *, current_revision: int) -> dict[str, Any]:
    """Normalize a replica set into a rollout history entry."""

    spec = getattr(replica_set, "spec", None)
    status = getattr(replica_set, "status", None)
    revision = revision_number(replica_set)
    return {
        "revision": revision,
        "replicas": getattr(spec, "replicas", 0) or 0,
        "ready_replicas": getattr(status, "ready_replicas", 0) or 0,
        "images": template_images(replica_set),
        "current": revision == current_revision,
    }


def select_rollback_revision(
    history: list[dict[str, Any]],
    requested_revision: int | None = None,
) -> tuple[int | None, str | None]:
    """Choose a rollback revision from normalized history."""

    if requested_revision is not None:
        for entry in history:
            if entry["revision"] == requested_revision:
                return requested_revision, None
        return None, "requested_revision_not_found"

    non_current = [entry["revision"] for entry in history if not entry.get("current")]
    if not non_current:
        return None, "no_previous_revision"
    return max(non_current), None


def deployment_template_patch(replica_set: Any) -> dict[str, Any]:
    """Build the patch body used for deployment rollback."""

    template = getattr(getattr(replica_set, "spec", None), "template", None)
    if hasattr(template, "to_dict"):
        template_payload = template.to_dict()
    else:
        template_payload = template
    return {"spec": {"template": template_payload}}
