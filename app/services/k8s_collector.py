"""Read-only Kubernetes collector for pod logs and events."""

import asyncio
import logging
from dataclasses import dataclass

from kubernetes import client, config
from kubernetes.client.rest import ApiException

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PodContext:
    """Collected read-only Kubernetes context for a pod."""

    logs: str
    events: list[str]


def _load_k8s_core_v1_api() -> client.CoreV1Api:
    """Load in-cluster Kubernetes config with fallback to local kubeconfig."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.CoreV1Api()


def _fetch_pod_context_sync(
    namespace: str,
    pod_name: str,
    tail_lines: int,
    api: client.CoreV1Api | None = None,
) -> PodContext:
    """Synchronously fetch read-only pod logs and events."""
    if not pod_name:
        return PodContext(logs="No pod name provided in alert labels.", events=[])

    core_api = api or _load_k8s_core_v1_api()

    try:
        logs = core_api.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            tail_lines=tail_lines,
        )
    except ApiException as exc:
        logger.warning("Failed to read logs for %s/%s: %s", namespace, pod_name, exc)
        logs = f"Unable to read pod logs ({exc.status}): {exc.reason}"
    except (config.ConfigException, OSError) as exc:
        logger.warning("Unexpected error reading logs for %s/%s: %s", namespace, pod_name, exc)
        logs = f"Unable to read pod logs: {exc}"

    events: list[str] = []
    try:
        event_list = core_api.list_namespaced_event(
            namespace=namespace,
            field_selector=f"involvedObject.name={pod_name}",
        )
        for item in event_list.items[-10:]:
            reason = getattr(item, "reason", "Unknown")
            message = getattr(item, "message", "")
            event_type = getattr(item, "type", "Normal")
            events.append(f"[{event_type}] {reason}: {message}")
    except (ApiException, config.ConfigException, OSError) as exc:
        logger.warning("Failed to read events for %s/%s: %s", namespace, pod_name, exc)

    return PodContext(logs=logs or "(empty pod logs)", events=events)


async def collect_pod_context(
    namespace: str,
    pod_name: str,
    tail_lines: int = 50,
    api: client.CoreV1Api | None = None,
) -> PodContext:
    """Asynchronously collect read-only pod logs and events."""
    return await asyncio.to_thread(
        _fetch_pod_context_sync,
        namespace,
        pod_name,
        tail_lines,
        api,
    )
