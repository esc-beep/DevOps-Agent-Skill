"""Kubernetes authentication and provider construction helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from devops_backend.kubernetes import rollouts


class KubernetesProviderUnavailableError(RuntimeError):
    """Raised when the Kubernetes provider cannot be constructed."""


def _cpu_to_millicores(cpu_value: str) -> int:
    if cpu_value.endswith("m"):
        return int(cpu_value[:-1])
    return int(float(cpu_value) * 1000)


@dataclass(slots=True)
class KubernetesApiProvider:
    """Thin wrapper around Kubernetes API clients used by runtime scenarios."""

    apps_v1: Any
    core_v1: Any
    custom_objects: Any

    def get_deployment_rollout(self, namespace: str, deployment: str) -> dict[str, Any]:
        deployment_obj = self.apps_v1.read_namespaced_deployment(
            name=deployment,
            namespace=namespace,
        )
        selector = deployment_obj.spec.selector.match_labels or {}
        conditions = []
        for condition in deployment_obj.status.conditions or []:
            conditions.append(
                {
                    "type": condition.type,
                    "status": condition.status,
                    "reason": getattr(condition, "reason", None),
                    "message": getattr(condition, "message", None),
                }
            )

        return {
            "name": deployment_obj.metadata.name,
            "namespace": namespace,
            "desired_replicas": deployment_obj.spec.replicas or 0,
            "available_replicas": deployment_obj.status.available_replicas or 0,
            "updated_replicas": deployment_obj.status.updated_replicas or 0,
            "unavailable_replicas": deployment_obj.status.unavailable_replicas or 0,
            "selector": ",".join(f"{key}={value}" for key, value in selector.items()),
            "conditions": conditions,
        }

    def list_pods(self, namespace: str, deployment: str) -> list[dict[str, Any]]:
        deployment_obj = self.apps_v1.read_namespaced_deployment(
            name=deployment,
            namespace=namespace,
        )
        selector = deployment_obj.spec.selector.match_labels or {}
        selector_query = ",".join(f"{key}={value}" for key, value in selector.items())

        pod_list = self.core_v1.list_namespaced_pod(
            namespace=namespace,
            label_selector=selector_query,
        )
        metrics_by_name = self._load_pod_metrics(namespace=namespace, selector_query=selector_query)

        normalized: list[dict[str, Any]] = []
        for pod in pod_list.items:
            restart_count = sum(
                (container.restart_count or 0)
                for container in (pod.status.container_statuses or [])
            )
            ready_count = sum(
                1 for container in (pod.status.container_statuses or []) if container.ready
            )
            total_containers = len(pod.status.container_statuses or [])
            normalized.append(
                {
                    "name": pod.metadata.name,
                    "phase": pod.status.phase,
                    "cpu_millicores": metrics_by_name.get(pod.metadata.name, 0),
                    "restarts": restart_count,
                    "ready_containers": ready_count,
                    "total_containers": total_containers,
                }
            )
        return normalized

    def _load_pod_metrics(self, namespace: str, selector_query: str) -> dict[str, int]:
        try:
            payload = self.custom_objects.list_namespaced_custom_object(
                group="metrics.k8s.io",
                version="v1beta1",
                namespace=namespace,
                plural="pods",
                label_selector=selector_query,
            )
        except Exception:
            return {}

        metrics_by_name: dict[str, int] = {}
        for item in payload.get("items", []):
            cpu_total = 0
            for container in item.get("containers", []):
                cpu_total += _cpu_to_millicores(container["usage"]["cpu"])
            metrics_by_name[item["metadata"]["name"]] = cpu_total
        return metrics_by_name

    def list_events(self, namespace: str, deployment: str) -> list[dict[str, Any]]:
        events = self.core_v1.list_namespaced_event(namespace=namespace)
        normalized: list[dict[str, Any]] = []
        for event in events.items:
            involved_name = getattr(getattr(event, "involved_object", None), "name", "")
            if deployment not in involved_name:
                continue
            normalized.append(
                {
                    "reason": event.reason,
                    "message": event.message,
                    "type": event.type,
                    "count": event.count or 1,
                }
            )
        return normalized

    def scale_deployment(
        self,
        namespace: str,
        deployment: str,
        replicas: int,
    ) -> dict[str, Any]:
        self.apps_v1.patch_namespaced_deployment_scale(
            name=deployment,
            namespace=namespace,
            body={"spec": {"replicas": replicas}},
        )
        return self.get_deployment_rollout(namespace=namespace, deployment=deployment)

    def list_rollout_history(self, namespace: str, deployment: str) -> list[dict[str, Any]]:
        deployment_obj = self.apps_v1.read_namespaced_deployment(
            name=deployment,
            namespace=namespace,
        )
        selector = deployment_obj.spec.selector.match_labels or {}
        selector_query = ",".join(f"{key}={value}" for key, value in selector.items())
        current_revision = int(
            (
                getattr(deployment_obj.metadata, "annotations", {}) or {}
            ).get("deployment.kubernetes.io/revision", "0")
        )
        replica_sets = self.apps_v1.list_namespaced_replica_set(
            namespace=namespace,
            label_selector=selector_query,
        )
        history = [
            rollouts.build_history_entry(replica_set, current_revision=current_revision)
            for replica_set in replica_sets.items
        ]
        return sorted(history, key=lambda item: item["revision"], reverse=True)

    def rollout_undo(
        self,
        namespace: str,
        deployment: str,
        revision: int,
    ) -> dict[str, Any]:
        deployment_obj = self.apps_v1.read_namespaced_deployment(
            name=deployment,
            namespace=namespace,
        )
        selector = deployment_obj.spec.selector.match_labels or {}
        selector_query = ",".join(f"{key}={value}" for key, value in selector.items())
        replica_sets = self.apps_v1.list_namespaced_replica_set(
            namespace=namespace,
            label_selector=selector_query,
        )

        target_replica_set = None
        for replica_set in replica_sets.items:
            if rollouts.revision_number(replica_set) == revision:
                target_replica_set = replica_set
                break

        if target_replica_set is None:
            raise KubernetesProviderUnavailableError(
                f"requested rollback revision {revision} was not found for deployment '{deployment}'."
            )

        patch_body = rollouts.deployment_template_patch(target_replica_set)
        self.apps_v1.patch_namespaced_deployment(
            name=deployment,
            namespace=namespace,
            body=patch_body,
        )
        rollout = self.get_deployment_rollout(namespace=namespace, deployment=deployment)
        rollout["target_revision"] = revision
        return rollout


def build_kubernetes_provider(cluster: str) -> KubernetesApiProvider:
    """Build a real Kubernetes provider from kubeconfig context."""

    try:
        from kubernetes import client, config
    except ImportError as exc:  # pragma: no cover - depends on environment.
        raise KubernetesProviderUnavailableError(
            "kubernetes dependency is required for live provider construction."
        ) from exc

    try:
        config.load_kube_config(context=cluster)
    except Exception as exc:  # pragma: no cover - depends on environment.
        raise KubernetesProviderUnavailableError(
            f"failed to load kubeconfig for cluster context '{cluster}'."
        ) from exc

    return KubernetesApiProvider(
        apps_v1=client.AppsV1Api(),
        core_v1=client.CoreV1Api(),
        custom_objects=client.CustomObjectsApi(),
    )
