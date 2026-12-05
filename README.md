![CI](https://github.com/ashutosh1311969-sketch/aiops-incident-triage/actions/workflows/ci.yml/badge.svg)

# AI-Powered Kubernetes Incident Triage & Runbook Automation

An event-driven AIOps platform starting with a Dockerized AI Log Analyzer (**Milestone 1**) and scaling into a Kubernetes-native Incident Triage & Runbook Automation system (**Milestone 2**).

## Architecture

### Milestone 1 (Standalone AI Log Analyzer)
- **FastAPI Service (`app/main.py`)**: Exposes `GET /health` and `POST /analyze-log`.
- **Structured LLM Output (`app/schemas.py`, `app/services/llm_analyzer.py`)**: Uses `google-genai` (`gemini-3.5-flash-lite` by default) with JSON schema enforcement validated against `TriageReport` (Pydantic v2).
- **Configuration (`app/config.py`)**: Reads `GEMINI_API_KEY`, `LLM_MODEL`, `GITHUB_TOKEN`, `GITHUB_REPO`, `SLACK_WEBHOOK_URL`, and `DISCORD_WEBHOOK_URL` from environment variables / `.env` via `pydantic-settings`.
- **CI/CD (`.github/workflows/ci.yml`)**: Runs `ruff`, `pytest` (mocked LLM calls), Docker image build, and Trivy (`CRITICAL`) vulnerability scan on `main`.

### Milestone 2 (Kubernetes AIOps System)
- **Demo Target App (`demo-app/`)**: Exposes `/health`, `/metrics` (`prometheus_client`), `/trigger-error` (HTTP 500s), and `/trigger-oom` (memory allocation until `OOMKilled`).
- **Monitoring Stack (`k8s/alertmanager-values.yaml`, `k8s/prometheus-rules.yaml`)**: `kube-prometheus-stack` in `monitoring` scrapes `demo-app` via `ServiceMonitor` and routes `High5xxErrorRate` / `PodOOMKilled` alerts to `http://triage-service.aiops.svc.cluster.local:8000/webhook/alertmanager`.
- **Read-Only RBAC (`k8s/rbac.yaml`)**: `triage-sa` is bound to `triage-readonly-role` with strictly `get`, `list`, `watch` permissions (never destructive `kubectl` mutations).
- **Triage Pipeline (`app/services/`)**:
  - `k8s_collector.py`: Fetches the last 50 lines of pod logs and recent pod events.
  - `git_collector.py`: Fetches the last 5 commits from `GITHUB_REPO`.
  - `llm_analyzer.py`: Produces a validated `TriageReport` from logs, events, and commits.
  - `runbook_pr.py`: Opens a GitHub PR adding/updating `runbooks/<alertname>.md` on branch `runbook/<alertname>-<timestamp>`.
  - `notifier.py`: Posts a summary card to Slack and/or Discord webhooks.

---

## Local Setup (macOS Apple Silicon + OrbStack)

### 1. Configure Environment Variables
```bash
cp .env.example .env
# Set GEMINI_API_KEY (and optionally GITHUB_TOKEN, GITHUB_REPO, SLACK_WEBHOOK_URL, DISCORD_WEBHOOK_URL)
```

### 2. Milestone 1: Docker Compose
```bash
docker compose up --build -d
curl -s http://localhost:8000/health
curl -s -X POST http://localhost:8000/analyze-log \
  -H "Content-Type: application/json" \
  -d '{"service_name":"payment-api","log_snippet":"FATAL: Out of memory","environment":"prod"}'
```

### 3. Milestone 2: OrbStack Kubernetes + Helm
```bash
kubectl config use-context orbstack

# Build local ARM64 images (shared directly with OrbStack K8s via imagePullPolicy: Never)
docker build -f app/Dockerfile -t aiops-triage:latest .
docker build -f demo-app/Dockerfile -t demo-app:latest .

# Install kube-prometheus-stack
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace -f k8s/alertmanager-values.yaml --wait

# Deploy aiops namespace, secrets, RBAC, apps, and PrometheusRule
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic triage-secrets -n aiops --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/rbac.yaml -f k8s/triage-deployment.yaml -f k8s/demo-app-deployment.yaml -f k8s/prometheus-rules.yaml

# Verify pods
kubectl get pods -n aiops
kubectl get pods -n monitoring
```

### 4. Run Chaos Test
```bash
./scripts/chaos_test.sh
```

---

## Running Tests Locally

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r app/requirements.txt ruff
ruff check app demo-app
pytest app/tests -v
```
