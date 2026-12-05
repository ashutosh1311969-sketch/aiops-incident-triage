# Technical Specification: AI-Powered Kubernetes Incident Triage & Runbook Automation

## 1. Executive Summary
An event-driven AIOps platform that starts as a standalone Dockerized AI Log Analyzer (Milestone 1) and scales into a Kubernetes-native Incident Triage & Runbook Automation system (Milestone 2). When Prometheus Alertmanager fires an alert, the service collects pod logs, Kubernetes events, and recent Git commits, analyzes them with an LLM, posts a structured root-cause report to Slack/Discord, and opens a GitHub Pull Request updating the /runbooks directory.

## 2. Repository Structure

    aiops-incident-triage/
    ├── GEMINI.md
    ├── Technical_Specification.md
    ├── README.md
    ├── .env.example
    ├── .gitignore
    ├── docker-compose.yml
    ├── .github/workflows/ci.yml
    ├── app/
    │   ├── Dockerfile
    │   ├── requirements.txt
    │   ├── main.py
    │   ├── config.py
    │   ├── schemas.py
    │   ├── services/
    │   │   ├── llm_analyzer.py
    │   │   ├── k8s_collector.py
    │   │   ├── git_collector.py
    │   │   ├── notifier.py
    │   │   └── runbook_pr.py
    │   └── tests/
    │       ├── test_analyzer.py
    │       └── test_webhook.py
    ├── demo-app/
    │   ├── Dockerfile
    │   └── server.py
    ├── k8s/
    │   ├── namespace.yaml
    │   ├── rbac.yaml
    │   ├── triage-deployment.yaml
    │   ├── demo-app-deployment.yaml
    │   ├── prometheus-rules.yaml
    │   └── alertmanager-values.yaml
    ├── runbooks/
    │   └── README.md
    └── scripts/
        └── chaos_test.sh

## 3. Milestone 1: Beginner Foundation (Dockerized AI Log Analyzer + CI/CD)

### Functional Requirements
1. FastAPI Service (app/main.py):
   - GET /health: Returns {"status": "ok"}.
   - POST /analyze-log: Accepts {"service_name": str, "log_snippet": str, "environment": str}.
2. Structured LLM Output (app/schemas.py):
   - Enforce a Pydantic model TriageReport:
     - error_type: str (e.g., OOMKilled, ConnectionRefused, NullPointerException)
     - severity: Literal["low", "medium", "high", "critical"]
     - root_cause: str (concise 2-3 sentence explanation)
     - confidence_score: float (0.0 to 1.0)
     - remediation_steps: list[str] (exact kubectl or code steps)
     - runbook_markdown: str (ready-to-commit Markdown section)
3. Containerization:
   - Multi-stage app/Dockerfile running as a non-root user.
   - docker-compose.yml to run the service locally on port 8000.
4. CI/CD Pipeline (.github/workflows/ci.yml):
   - Trigger on push and PR to main.
   - Steps: ruff lint check -> pytest unit tests (mocking LLM calls) -> Docker image build -> trivy vulnerability scan (fail on CRITICAL).

### Milestone 1 Verification Criteria
- pytest passes 100% with mocked LLM responses.
- docker compose up --build starts cleanly and curl -X POST http://localhost:8000/analyze-log returns a valid TriageReport JSON.

## 4. Milestone 2: Full Kubernetes AIOps System

### Functional Requirements
1. Demo Target App (demo-app/):
   - Exposes Prometheus metrics (/metrics) using prometheus_client.
   - /trigger-error: Returns HTTP 500s to trip High5xxErrorRate.
   - /trigger-oom: Allocates memory until Kubernetes kills the pod (OOMKilled).
2. Monitoring Stack:
   - Install kube-prometheus-stack via Helm into namespace monitoring.
   - Configure alertmanager-values.yaml to send firing alerts to http://triage-service.aiops.svc.cluster.local:8000/webhook/alertmanager.
3. AIOps Triage Webhook (POST /webhook/alertmanager):
   - Parses Alertmanager v4 webhook payload.
   - Extracts namespace, pod, and alertname.
   - Calls k8s_collector.py (using in-cluster ServiceAccount with read-only RBAC) to pull the last 50 lines of pod logs + recent pod events.
   - Calls git_collector.py to pull the last 5 commits from GITHUB_REPO.
   - Passes combined context to llm_analyzer.py to generate a TriageReport.
4. Automated Notifications & Runbooks:
   - notifier.py posts a clean summary card (Alert Name, Pod, Root Cause, Remediation Steps) to Slack/Discord.
   - runbook_pr.py creates a new Git branch (runbook/<alertname>-<timestamp>), adds/updates runbooks/<alertname>.md, and opens a GitHub Pull Request.
5. Chaos Test Script (scripts/chaos_test.sh):
   - Port-forwards or curls demo-app to trigger a failure, waits for the alert, and prints the triage service logs to prove end-to-end execution.

### Milestone 2 Verification Criteria
- All pods in aiops and monitoring namespaces are Running.
- Running ./scripts/chaos_test.sh triggers an alert in Prometheus -> Alertmanager calls /webhook/alertmanager -> Slack/Discord receives the triage report -> GitHub PR is opened in /runbooks.
