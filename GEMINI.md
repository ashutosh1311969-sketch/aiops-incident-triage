# Project Rules & Constraints (GEMINI.md)

## Environment (macOS Apple Silicon)
- Target OS: macOS (ARM64 / Apple Silicon).
- Container Runtime: OrbStack with local Kubernetes (`orbstack` context).
- Always use `linux/arm64`-compatible base images (e.g., `python:3.12-slim`) for local builds to avoid x86 emulation overhead.
- Do NOT use `minikube` or `kind` image-loading hacks; OrbStack shares local Docker images directly with Kubernetes pods (set `imagePullPolicy: Never` for local dev manifests).

## Coding & Architecture Standards
- Python 3.12+, FastAPI, Pydantic v2, strict type hints on all functions.
- Never hardcode API keys, tokens, or webhook URLs. Read all secrets from environment variables via `pydantic-settings`.
- All LLM responses MUST use structured JSON output validated by Pydantic schemas—never return raw unparsed markdown strings from the API.
- **Human-in-the-Loop Safety Guardrail:** The AI triage service MUST NEVER execute destructive `kubectl` commands (`delete`, `apply`, `scale`, `restart`). It may only read cluster state, send Slack/Discord alerts, and open GitHub PRs for runbooks.

## Workflow & Verification Rules
- Build and verify **Milestone 1** completely (including passing `pytest` and a working Docker container) before starting **Milestone 2**.
- After modifying code or manifests, always run the corresponding verification command (`pytest`, `docker compose up`, or `kubectl get pods`) and inspect the output before marking a task complete.
- Keep `README.md` updated with architecture notes and local setup commands.
