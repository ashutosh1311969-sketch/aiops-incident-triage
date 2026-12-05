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


async def analyze_log_snippet(
    request: AnalyzeLogRequest,
    settings: Settings,
    client: genai.Client | None = None,
) -> TriageReport:
    """Analyze a log snippet using Gemini and return a validated TriageReport."""
    if client is None:
        if not settings.gemini_api_key.strip():
            raise LLMConfigurationError("GEMINI_API_KEY is not configured.")
        client = genai.Client(api_key=settings.gemini_api_key)

    try:
        response = await client.aio.models.generate_content(
            model=settings.llm_model,
            contents=_build_prompt(request),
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
