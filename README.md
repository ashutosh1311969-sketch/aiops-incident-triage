[![CI](https://github.com/ashutosh1311969-sketch/aiops-incident-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/ashutosh1311969-sketch/aiops-incident-triage/actions/workflows/ci.yml)

# AI-Powered Kubernetes Incident Triage & Runbook Automation

Event-driven AIOps platform built with Python 3.12, FastAPI, Pydantic v2, and Gemini. It ingests Prometheus Alertmanager webhooks, collects read-only Kubernetes pod logs/events and recent Git commits, generates a structured `TriageReport` JSON payload, notifies Slack/Discord, and opens a GitHub Pull Request updating `/runbooks`—without ever executing destructive cluster mutations.

---

## Architecture (Milestone 2 Pipeline)

```mermaid
flowchart LR
    A["demo-app<br/>(/metrics, /trigger-error, /trigger-oom)"] -->|Scraped by| B["Prometheus<br/>(High5xxErrorRate / PodOOMKilled)"]
    B -->|Fires alert| C["Alertmanager<br/>(k8s/alertmanager-values.yaml)"]
    C -->|POST /webhook/alertmanager| D["triage-service<br/>(FastAPI + Pydantic v2)"]
    D -->|Read-only RBAC| E["k8s_collector.py<br/>(Pod logs + events)"]
    D -->|GitHub REST API| F["git_collector.py<br/>(Last 5 commits)"]
    E & F --> G["llm_analyzer.py<br/>(Gemini Structured JSON)"]
    G -->|Validated TriageReport| H["runbook_pr.py<br/>(GitHub PR -> /runbooks)"]
    G -->|Validated TriageReport| I["notifier.py<br/>(Slack / Discord)"]
```

---

## Sample `TriageReport` Response

```json
{
  "error_type": "High5xxErrorRate",
  "severity": "critical",
  "root_cause": "The demo-app service is returning HTTP 500 responses on /trigger-error due to a simulated upstream database timeout. Elevated 5xx rates tripped the High5xxErrorRate PrometheusRule.",
  "confidence_score": 0.93,
  "remediation_steps": [
    "kubectl logs -n aiops deployment/demo-app --tail=50",
    "kubectl describe pod -l app=demo-app -n aiops",
    "Inspect recent commits touching database connection pooling or timeout thresholds."
  ],
  "runbook_markdown": "## High5xxErrorRate\n\n### Diagnosis\n1. Check pod logs: `kubectl logs -n aiops deployment/demo-app --tail=50`\n2. Inspect pod events: `kubectl describe pod -l app=demo-app -n aiops`\n"
}
```

---

## Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | Yes | `""` | Google Gemini API key read via `pydantic-settings` |
| `LLM_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model ID used for structured JSON output |
| `LOG_LEVEL` | No | `INFO` | Application logging level |
| `GITHUB_TOKEN` | No | `""` | GitHub PAT for reading commits and opening runbook PRs |
| `GITHUB_REPO` | No | `""` | Target repository in `owner/repo` format |
| `GITHUB_BASE_BRANCH` | No | `main` | Base branch for automated `runbook/*` PRs |
| `SLACK_WEBHOOK_URL` | No | `""` | Slack incoming webhook URL (skipped if unset) |
| `DISCORD_WEBHOOK_URL` | No | `""` | Discord webhook URL (skipped if unset) |
| `K8S_LOG_TAIL_LINES` | No | `50` | Number of pod log lines collected per alert |

---

## Quickstart

### Milestone 1: Docker Compose (Local API)
```bash
cp .env.example .env
# Set GEMINI_API_KEY in .env

docker compose up --build -d
curl -s http://localhost:8000/health
curl -s -X POST http://localhost:8000/analyze-log \
  -H "Content-Type: application/json" \
  -d '{"service_name":"payment-api","log_snippet":"FATAL: Out of memory: Killed process 1","environment":"prod"}'
```

### Milestone 2: OrbStack Kubernetes + Helm
```bash
kubectl config use-context orbstack

# 1. Build ARM64 images shared directly with OrbStack K8s (imagePullPolicy: Never)
docker build -f app/Dockerfile -t aiops-triage:latest .
docker build -f demo-app/Dockerfile -t demo-app:latest .

# 2. Install kube-prometheus-stack with Alertmanager webhook routing
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace -f k8s/alertmanager-values.yaml --wait

# 3. Deploy namespace, secrets, read-only RBAC, workloads, and PrometheusRules
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic triage-secrets -n aiops --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/rbac.yaml -f k8s/triage-deployment.yaml -f k8s/demo-app-deployment.yaml -f k8s/prometheus-rules.yaml

# 4. Verify pods and run chaos test
kubectl get pods -n aiops
kubectl get pods -n monitoring
./scripts/chaos_test.sh
```

---

## Local Verification & Docs

- **Lint & Unit Tests**:
  ```bash
  python3.12 -m venv .venv && source .venv/bin/activate
  pip install -r app/requirements.txt ruff
  ruff check app demo-app
  pytest app/tests -v
  ```
- **Architecture & Security**: See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [SECURITY.md](SECURITY.md).
