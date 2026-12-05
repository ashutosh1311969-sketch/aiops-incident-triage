"""FastAPI application entrypoint for the AIOps Incident Triage service."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status

from app.config import Settings, get_settings
from app.schemas import AnalyzeLogRequest, HealthResponse, TriageReport
from app.services.llm_analyzer import (
    LLMAnalysisError,
    LLMConfigurationError,
    analyze_log_snippet,
)

app = FastAPI(
    title="AIOps Incident Triage Service",
    description="AI-powered Kubernetes incident triage and log analysis API.",
    version="0.1.0",
)


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status="ok")


@app.post("/analyze-log", response_model=TriageReport, tags=["triage"])
async def analyze_log(
    payload: AnalyzeLogRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TriageReport:
    """Analyze a log snippet and return a structured TriageReport."""
    try:
        return await analyze_log_snippet(payload, settings)
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMAnalysisError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
