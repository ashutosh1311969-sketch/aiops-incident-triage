# Security Policy & Controls

## 1. Read-Only Kubernetes Permissions
- `triage-service` authenticates via `ServiceAccount` `triage-sa` bound to `triage-readonly-role` ([k8s/rbac.yaml](k8s/rbac.yaml)).
- Permitted verbs are restricted to `get`, `list`, and `watch` on `pods`, `pods/log`, `events`, `namespaces`, `deployments`, and `replicasets`.
- No write, delete, scale, or pod-exec permissions are granted, preventing autonomous destructive cluster mutations.

## 2. Non-Root Container Design
- Both [app/Dockerfile](app/Dockerfile) and [demo-app/Dockerfile](demo-app/Dockerfile) use minimal `python:3.12-slim` (`linux/arm64`) base images.
- `app/Dockerfile` uses a multi-stage build so build tooling is excluded from the runtime image.
- Both runtime containers create and switch to an unprivileged system user (`USER appuser`, UID `100`) before starting `uvicorn`.

## 3. CI Vulnerability Scanning (Trivy)
- Every push and pull request to `main` runs [.github/workflows/ci.yml](.github/workflows/ci.yml):
  1. `ruff check app`
  2. `pytest app/tests -v` (with mocked LLM/API calls)
  3. Docker image build (`app/Dockerfile`)
  4. Trivy container scan (`aquasecurity/trivy-action`) configured with `severity: CRITICAL`, `ignore-unfixed: true`, and `exit-code: 1` to fail builds on critical vulnerabilities.

## 4. Secret Management
- No API keys, tokens, or webhook URLs are hardcoded in source files or Kubernetes manifests.
- All secrets (`GEMINI_API_KEY`, `GITHUB_TOKEN`, `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL`) are loaded from environment variables via `pydantic-settings` ([app/config.py](app/config.py)).
- `.env` is excluded from version control via [.gitignore](.gitignore); only placeholder templates are stored in [.env.example](.env.example).
- In Kubernetes, secrets are injected from `triage-secrets` (`kubectl create secret generic ... --from-env-file=.env`) rather than stored in YAML manifests.
