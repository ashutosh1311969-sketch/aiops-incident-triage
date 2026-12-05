"""Pydantic v2 request and structured response schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: Literal["ok"] = "ok"


class AnalyzeLogRequest(BaseModel):
    """Input payload for log snippet triage analysis."""

    service_name: str = Field(..., min_length=1, description="Name of the service emitting the log.")
    log_snippet: str = Field(..., min_length=1, description="Raw log snippet to analyze.")
    environment: str = Field(..., min_length=1, description="Target environment (e.g., prod, staging).")


class TriageReport(BaseModel):
    """Structured root-cause triage report returned by the LLM analyzer."""

    error_type: str = Field(..., min_length=1, description="Short error classification, e.g., OOMKilled.")
    severity: Literal["low", "medium", "high", "critical"] = Field(
        ..., description="Incident severity level."
    )
    root_cause: str = Field(..., min_length=1, description="Concise 2-3 sentence root-cause explanation.")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0.")
    remediation_steps: list[str] = Field(
        ..., min_length=1, description="Actionable kubectl inspection or code/config remediation steps."
    )
    runbook_markdown: str = Field(
        ..., min_length=1, description="Ready-to-commit Markdown runbook section."
    )
