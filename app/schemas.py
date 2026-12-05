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


class AlertmanagerAlert(BaseModel):
    """Single alert object inside an Alertmanager v4 webhook payload."""

    status: str = "firing"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: str = ""
    endsAt: str = ""
    generatorURL: str = ""


class AlertmanagerWebhookPayload(BaseModel):
    """Alertmanager v4 webhook payload."""

    version: str = "4"
    status: str = "firing"
    receiver: str = ""
    alerts: list[AlertmanagerAlert] = Field(default_factory=list)
    commonLabels: dict[str, str] = Field(default_factory=dict)
    commonAnnotations: dict[str, str] = Field(default_factory=dict)


class AlertTriageResult(BaseModel):
    """Per-alert triage outcome returned by the webhook endpoint."""

    alertname: str
    namespace: str
    pod: str
    report: TriageReport
    notifications_sent: list[str] = Field(default_factory=list)
    runbook_pr_url: str | None = None


class WebhookTriageResponse(BaseModel):
    """Structured response for POST /webhook/alertmanager."""

    processed: int
    results: list[AlertTriageResult] = Field(default_factory=list)
