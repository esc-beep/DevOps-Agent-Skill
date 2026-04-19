"""Event investigation helpers."""

from __future__ import annotations

from typing import Any


def summarize_workload_events(
    provider: Any,
    *,
    namespace: str,
    deployment: str,
    limit: int = 5,
) -> dict[str, Any]:
    """Collect recent workload events related to the target deployment."""

    rows = provider.list_events(namespace=namespace, deployment=deployment)[:limit]
    if not rows:
        return {"summary": "No recent Kubernetes events matched the target.", "evidence": []}

    summary = f"Collected {len(rows)} recent Kubernetes events for the target deployment."
    evidence = [
        {
            "source": "kubernetes",
            "kind": "k8s_event",
            "resource": deployment,
            "details": row,
        }
        for row in rows
    ]
    return {"summary": summary, "evidence": evidence}
