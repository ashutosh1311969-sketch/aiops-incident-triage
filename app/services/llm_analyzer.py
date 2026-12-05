"""LLM-powered log analysis service returning validated TriageReport schemas."""

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import Settings
from app.schemas import AnalyzeLogRequest, TriageReport

SYSTEM_INSTRUCTION = (
    "You are an expert Site Reliability Engineer performing incident triage. "
    "Analyze the provided service log snippet and return a structured JSON triage report. "
    "Keep root_cause concise (2-3 sentences). "
    "Ensure remediation_steps prioritize read-only diagnostics and safe code/config fixes "
    "for human review rather than automated destructive cluster mutations. "
    "Provide a clean, ready-to-commit Markdown section in runbook_markdown."
)


class LLMConfigurationError(RuntimeError):
    """Raised when required LLM credentials or settings are missing."""


class LLMAnalysisError(RuntimeError):
    """Raised when the LLM call fails or returns invalid structured output."""


def _build_prompt(request: AnalyzeLogRequest) -> str:
    """Build the user prompt from an AnalyzeLogRequest."""
    return (
        f"Service: {request.service_name}\n"
        f"Environment: {request.environment}\n"
        f"Log Snippet:\n```\n{request.log_snippet}\n```"
    )


def _build_incident_prompt(
    alertname: str,
    namespace: str,
    pod: str,
    annotations: dict[str, str],
    pod_logs: str,
    pod_events: list[str],
    recent_commits: list[str],
) -> str:
    """Build a structured incident triage prompt from Kubernetes and Git context."""
    events_block = "\n".join(pod_events) if pod_events else "(none)"
    commits_block = "\n".join(recent_commits) if recent_commits else "(none)"
    summary = annotations.get("summary") or annotations.get("description") or "N/A"
    return (
        f"Alert: {alertname}\n"
        f"Namespace: {namespace}\n"
        f"Pod: {pod}\n"
        f"Summary: {summary}\n\n"
        f"Pod Logs (tail):\n```\n{pod_logs}\n```\n\n"
        f"Recent Pod Events:\n{events_block}\n\n"
        f"Recent Git Commits:\n{commits_block}"
    )


async def _generate_triage_report(
    prompt: str,
    settings: Settings,
    client: genai.Client | None = None,
) -> TriageReport:
    """Send prompt to Gemini and validate the structured TriageReport response."""
    if client is None:
        if not settings.gemini_api_key.strip():
            raise LLMConfigurationError("GEMINI_API_KEY is not configured.")
        client = genai.Client(api_key=settings.gemini_api_key)

    try:
        response = await client.aio.models.generate_content(
            model=settings.llm_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=TriageReport,
                temperature=0.1,
            ),
        )
    except Exception as exc:
        raise LLMAnalysisError(f"LLM request failed: {exc}") from exc

    raw_text = getattr(response, "text", None)
    if not raw_text or not raw_text.strip():
        raise LLMAnalysisError("LLM returned an empty response.")

    try:
        return TriageReport.model_validate_json(raw_text)
    except ValidationError as exc:
        raise LLMAnalysisError(f"LLM response failed schema validation: {exc}") from exc


async def analyze_log_snippet(
    request: AnalyzeLogRequest,
    settings: Settings,
    client: genai.Client | None = None,
) -> TriageReport:
    """Analyze a log snippet using Gemini and return a validated TriageReport."""
    return await _generate_triage_report(_build_prompt(request), settings, client=client)


async def analyze_incident(
    alertname: str,
    namespace: str,
    pod: str,
    annotations: dict[str, str],
    pod_logs: str,
    pod_events: list[str],
    recent_commits: list[str],
    settings: Settings,
    client: genai.Client | None = None,
) -> TriageReport:
    """Analyze a Kubernetes Alertmanager incident with logs, events, and Git commits."""
    prompt = _build_incident_prompt(
        alertname=alertname,
        namespace=namespace,
        pod=pod,
        annotations=annotations,
        pod_logs=pod_logs,
        pod_events=pod_events,
        recent_commits=recent_commits,
    )
    return await _generate_triage_report(prompt, settings, client=client)
