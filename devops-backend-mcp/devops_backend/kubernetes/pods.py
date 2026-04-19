"""Pod investigation helpers."""

from __future__ import annotations

from typing import Any


def summarize_high_cpu_pods(
    provider: Any,
    *,
    namespace: str,
    deployment: str,
    limit: int = 3,
) -> dict[str, Any]:
    """Collect and summarize the highest CPU pods for a deployment."""

    pod_rows = provider.list_pods(namespace=namespace, deployment=deployment)
    top_pods = sorted(
        pod_rows,
        key=lambda row: (row.get("cpu_millicores", 0), row.get("restarts", 0)),
        reverse=True,
    )[:limit]

    if not top_pods:
        return {
            "summary": "No pods were returned for the resolved deployment target.",
            "evidence": [],
        }

    highest = top_pods[0]
    summary = (
        f"Highest CPU pod is {highest['name']} at {highest.get('cpu_millicores', 0)}m "
        f"with {highest.get('restarts', 0)} restarts."
    )
    evidence = [
        {
            "source": "kubernetes",
            "kind": "pod_cpu",
            "resource": pod["name"],
            "details": pod,
        }
        for pod in top_pods
    ]
    return {"summary": summary, "evidence": evidence}
