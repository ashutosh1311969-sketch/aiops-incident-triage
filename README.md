# AI-Powered Kubernetes Incident Triage & Runbook Automation

An event-driven AIOps platform starting with a Dockerized AI Log Analyzer (**Milestone 1**) and scaling into a Kubernetes-native Incident Triage & Runbook Automation system (**Milestone 2**).

## Architecture (Milestone 1)

- **FastAPI Service (`app/main.py`)**: Exposes `GET /health` and `POST /analyze-log`.
- **Structured LLM Output (`app/schemas.py`, `app/services/llm_analyzer.py`)**: Uses `google-genai` (`gemini-2.5-flash` by default) with JSON schema enforcement validated against `TriageReport` (Pydantic v2).
- **Configuration (`app/config.py`)**: Reads `GEMINI_API_KEY`, `LLM_MODEL`, and `LOG_LEVEL` from environment variables / `.env` via `pydantic-settings`.
- **Containerization (`app/Dockerfile`, `docker-compose.yml`)**: Multi-stage `linux/arm64`-compatible `python:3.12-slim` image running as a non-root user (`appuser`) on port `8000`.
- **CI/CD (`.github/workflows/ci.yml`)**: Runs `ruff`, `pytest` (mocked LLM calls), Docker image build, and Trivy `CRITICAL` vulnerability scan on `main`.

## Local Setup (macOS Apple Silicon + OrbStack)

1. **Configure environment variables**:
   ```bash
   cp .env.example .env
   # Set GEMINI_API_KEY in .env
   ```

2. **Run locally with Docker Compose**:
   ```bash
   docker compose up --build -d
   ```

3. **Verify endpoints**:
   ```bash
   curl -s http://localhost:8000/health
   # {"status":"ok"}

   curl -s -X POST http://localhost:8000/analyze-log \
     -H "Content-Type: application/json" \
     -d '{
       "service_name": "payment-api",
       "log_snippet": "FATAL: Out of memory: Killed process 1 (python3) total-vm:2097152kB",
       "environment": "prod"
     }'
   ```

## Running Tests Locally

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r app/requirements.txt ruff
ruff check app
pytest app/tests -v
```
