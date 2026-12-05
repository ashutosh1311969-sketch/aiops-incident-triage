"""FastAPI application entrypoint for the AIOps Incident Triage service."""

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status

from app.config import Settings, get_settings
from app.schemas import (
    AlertmanagerWebhookPayload,
    AlertTriageResult,
    AnalyzeLogRequest,
    HealthResponse,
    TriageReport,
    WebhookTriageResponse,
)
from app.services.git_collector import collect_recent_commits
from app.services.k8s_collector import collect_pod_context
from app.services.llm_analyzer import (
    LLMAnalysisError,
    LLMConfigurationError,
    analyze_incident,
    analyze_log_snippet,
)
from app.services.notifier import send_triage_notifications
from app.services.runbook_pr import create_runbook_pr

logger = logging.getLogger(__name__)

app = FastAPI(
    title="AIOps Incident Triage Service",
    description="AI-powered Kubernetes incident triage and log analysis API.",
    version="0.2.0",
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


@app.post("/webhook/alertmanager", response_model=WebhookTriageResponse, tags=["webhook"])
async def alertmanager_webhook(
    payload: AlertmanagerWebhookPayload,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WebhookTriageResponse:
    """Process Alertmanager v4 firing alerts, run AI triage, notify, and open runbook PRs."""
    firing_alerts = [alert for alert in payload.alerts if alert.status == "firing"]
    results: list[AlertTriageResult] = []

    for alert in firing_alerts:
        labels = {**payload.commonLabels, **alert.labels}
        annotations = {**payload.commonAnnotations, **alert.annotations}
        alertname = labels.get("alertname", "UnknownAlert")
        namespace = labels.get("namespace", "default")
        pod = labels.get("pod", "")

        logger.info("Triaging firing alert %s for %s/%s", alertname, namespace, pod or "<none>")

        pod_ctx = await collect_pod_context(
            namespace=namespace,
            pod_name=pod,
            tail_lines=settings.k8s_log_tail_lines,
        )
        recent_commits = await collect_recent_commits(settings=settings)

        try:
            report = await analyze_incident(
                alertname=alertname,
                namespace=namespace,
                pod=pod,
                annotations=annotations,
                pod_logs=pod_ctx.logs,
                pod_events=pod_ctx.events,
                recent_commits=recent_commits,
                settings=settings,
            )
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

        runbook_pr_url = await create_runbook_pr(
            alertname=alertname,
            report=report,
            settings=settings,
        )
        notifications_sent = await send_triage_notifications(
            alertname=alertname,
            namespace=namespace,
            pod=pod,
            report=report,
            settings=settings,
            runbook_pr_url=runbook_pr_url,
        )

        logger.info(
            "Triage complete for %s (%s/%s): severity=%s error_type=%s notifications=%s pr=%s",
            alertname,
            namespace,
            pod,
            report.severity,
            report.error_type,
            notifications_sent,
            runbook_pr_url,
        )
        results.append(
            AlertTriageResult(
                alertname=alertname,
                namespace=namespace,
                pod=pod,
                report=report,
                notifications_sent=notifications_sent,
                runbook_pr_url=runbook_pr_url,
            )
        )

    return WebhookTriageResponse(processed=len(results), results=results)
