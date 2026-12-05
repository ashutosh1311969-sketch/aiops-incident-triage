# System Architecture

## 1. Incident Lifecycle

1. **Detection (`demo-app` → Prometheus)**:
   - `demo-app` exposes `/metrics` via `prometheus_client` (including `http_requests_total`).
   - Prometheus scrapes `demo-app` every `10s` via the `ServiceMonitor` in [k8s/demo-app-deployment.yaml](../k8s/demo-app-deployment.yaml) and evaluates `High5xxErrorRate` and `PodOOMKilled` in [k8s/prometheus-rules.yaml](../k8s/prometheus-rules.yaml).
2. **Routing (Prometheus → Alertmanager → `triage-service`)**:
   - Firing alerts are routed by [k8s/alertmanager-values.yaml](../k8s/alertmanager-values.yaml) to `http://triage-service.aiops.svc.cluster.local:8000/webhook/alertmanager`.
3. **Context Collection (`app/services/`)**:
   - `k8s_collector.py` loads in-cluster credentials (`triage-sa`) and pulls the last `50` pod log lines plus the latest `10` pod events.
   - `git_collector.py` queries the GitHub REST API for the last `5` commits on `GITHUB_REPO`.
4. **Structured AI Triage (`llm_analyzer.py`)**:
   - Alert metadata, pod logs, pod events, and recent commits are sent to Gemini with `response_mime_type="application/json"` and `response_schema=TriageReport`.
   - Responses are strictly validated with `TriageReport.model_validate_json(...)` before leaving the service.
5. **Notification & Runbook PR (`notifier.py`, `runbook_pr.py`)**:
   - `runbook_pr.py` creates branch `runbook/<alertname>-<timestamp>`, commits `runbooks/<alertname>.md`, and opens a GitHub Pull Request.
   - `notifier.py` posts a summary card (severity, root cause, remediation steps, PR link) to Slack and/or Discord.

---

## 2. Read-Only Kubernetes RBAC Security Model

`triage-service` runs under `ServiceAccount` `triage-sa` in namespace `aiops`, bound to `ClusterRole` `triage-readonly-role` ([k8s/rbac.yaml](../k8s/rbac.yaml)):

| API Group | Resources | Allowed Verbs |
| --- | --- | --- |
| `""` (core) | `pods`, `pods/log`, `events`, `namespaces` | `get`, `list`, `watch` |
| `apps` | `deployments`, `replicasets` | `get`, `list`, `watch` |

The service has **zero write permissions** in Kubernetes and cannot `create`, `update`, `patch`, `delete`, or `exec` into any workload.

---

## 3. Human-in-the-Loop Design

- **No Autonomous Remediation**: The service never executes `kubectl delete`, `apply`, `scale`, or `restart`.
- **Advisory Output Only**: Remediation steps are returned as structured JSON recommendations and Slack/Discord alerts for an on-call engineer to review and execute.
- **PR-Gated Runbooks**: Runbook updates are proposed via GitHub Pull Requests (`runbook/<alertname>-<timestamp>`) rather than committed directly to `main`.

---

## 4. Production Hardening Roadmap

| Area | Current State (Milestone 2) | Production Target |
| --- | --- | --- |
| **PII & Secret Log Scrubbing** | Raw pod log tail (`50` lines) sent to LLM | Pre-LLM regex/NER redaction pipeline stripping bearer tokens, emails, IPs, and env secrets before egress |
| **Alert Deduplication & Storm Control** | Alertmanager `group_by` + `repeat_interval: 5m` | Redis-backed fingerprint cache (`alertname + namespace + pod + status`) with idempotency keys and rate limiting |
| **Async Queueing & Backpressure** | Synchronous webhook processing per firing alert | Decouple `POST /webhook/alertmanager` with an async worker queue (e.g., Redis Streams / SQS) and immediate `202 Accepted` |
| **Multi-Cluster Scaling** | Single OrbStack cluster (`incluster_config`) | Central triage control plane receiving webhooks from multiple clusters (Thanos/Mimir Ruler) with per-cluster kubeconfig/OIDC federation |
