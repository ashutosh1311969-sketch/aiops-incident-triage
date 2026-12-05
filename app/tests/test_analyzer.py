"""Unit tests for the Milestone 1 AI Log Analyzer service and FastAPI endpoints."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.main import app
from app.schemas import AnalyzeLogRequest, TriageReport
from app.services.llm_analyzer import (
    LLMAnalysisError,
    LLMConfigurationError,
    analyze_log_snippet,
)

SAMPLE_REPORT_DATA: dict[str, object] = {
    "error_type": "OOMKilled",
    "severity": "critical",
    "root_cause": (
        "The container exceeded its configured memory limit during a large payload allocation. "
        "The Linux kernel OOM killer terminated the process with exit code 137."
    ),
    "confidence_score": 0.94,
    "remediation_steps": [
        "kubectl describe pod payment-api-7d9f -n prod",
        "kubectl top pod payment-api-7d9f -n prod",
        "Increase memory limits in the deployment manifest after profiling heap usage.",
    ],
    "runbook_markdown": "## OOMKilled\n\n### Diagnosis\nInspect pod events and memory limits.\n",
}


def _make_mock_client(response_text: str) -> MagicMock:
    """Create a mocked google-genai Client returning response_text."""
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(text=response_text)
    )
    return client


def test_health_endpoint() -> None:
    """GET /health should return 200 OK with status=ok."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_triage_report_schema_validation() -> None:
    """TriageReport should validate bounds on confidence_score and severity."""
    valid = TriageReport(**SAMPLE_REPORT_DATA)
    assert valid.severity == "critical"

    with pytest.raises(ValidationError):
        TriageReport(**{**SAMPLE_REPORT_DATA, "confidence_score": 1.5})

    with pytest.raises(ValidationError):
        TriageReport(**{**SAMPLE_REPORT_DATA, "severity": "extreme"})


@pytest.mark.asyncio
async def test_analyze_log_snippet_success() -> None:
    """analyze_log_snippet should parse and validate structured JSON from Gemini."""
    expected = TriageReport(**SAMPLE_REPORT_DATA)
    mock_client = _make_mock_client(expected.model_dump_json())
    settings = Settings(gemini_api_key="test-key", llm_model="gemini-2.5-flash")
    request = AnalyzeLogRequest(
        service_name="payment-api",
        log_snippet="FATAL: Out of memory: Killed process 1 (python3)",
        environment="prod",
    )

    report = await analyze_log_snippet(request, settings, client=mock_client)

    assert report == expected
    mock_client.aio.models.generate_content.assert_awaited_once()
    call_kwargs = mock_client.aio.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-2.5-flash"


@pytest.mark.asyncio
async def test_analyze_log_snippet_missing_api_key() -> None:
    """analyze_log_snippet should raise LLMConfigurationError when key is empty."""
    settings = Settings(gemini_api_key="")
    request = AnalyzeLogRequest(
        service_name="payment-api",
        log_snippet="Error 500",
        environment="staging",
    )

    with pytest.raises(LLMConfigurationError):
        await analyze_log_snippet(request, settings)


@pytest.mark.asyncio
async def test_analyze_log_snippet_invalid_json() -> None:
    """analyze_log_snippet should raise LLMAnalysisError on malformed JSON."""
    mock_client = _make_mock_client("not valid json")
    settings = Settings(gemini_api_key="test-key")
    request = AnalyzeLogRequest(
        service_name="payment-api",
        log_snippet="ConnectionRefusedError",
        environment="prod",
    )

    with pytest.raises(LLMAnalysisError):
        await analyze_log_snippet(request, settings, client=mock_client)


def test_analyze_log_endpoint_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /analyze-log should return 200 and validated TriageReport JSON."""
    expected = TriageReport(**SAMPLE_REPORT_DATA)
    mock_client = _make_mock_client(expected.model_dump_json())

    monkeypatch.setattr(
        "app.services.llm_analyzer.genai.Client",
        lambda api_key: mock_client,
    )
    app.dependency_overrides[get_settings] = lambda: Settings(
        gemini_api_key="test-key", llm_model="gemini-2.5-flash"
    )
    try:
        client = TestClient(app)
        response = client.post(
            "/analyze-log",
            json={
                "service_name": "payment-api",
                "log_snippet": "Killed process 1 (python3): OOMKilled",
                "environment": "prod",
            },
        )
        assert response.status_code == 200
        assert TriageReport.model_validate(response.json()) == expected
    finally:
        app.dependency_overrides.clear()


def test_analyze_log_endpoint_missing_key_returns_503() -> None:
    """POST /analyze-log should return 503 when GEMINI_API_KEY is not set."""
    app.dependency_overrides[get_settings] = lambda: Settings(gemini_api_key="")
    try:
        client = TestClient(app)
        response = client.post(
            "/analyze-log",
            json={
                "service_name": "payment-api",
                "log_snippet": "Connection refused",
                "environment": "staging",
            },
        )
        assert response.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_analyze_log_endpoint_bad_llm_output_returns_502(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /analyze-log should return 502 if the LLM returns invalid JSON."""
    mock_client = _make_mock_client("{bad json")
    monkeypatch.setattr(
        "app.services.llm_analyzer.genai.Client",
        lambda api_key: mock_client,
    )
    app.dependency_overrides[get_settings] = lambda: Settings(gemini_api_key="test-key")
    try:
        client = TestClient(app)
        response = client.post(
            "/analyze-log",
            json={
                "service_name": "payment-api",
                "log_snippet": "Unhandled exception",
                "environment": "prod",
            },
        )
        assert response.status_code == 502
    finally:
        app.dependency_overrides.clear()


def test_analyze_log_endpoint_rejects_empty_fields() -> None:
    """POST /analyze-log should return 422 for empty required fields."""
    client = TestClient(app)
    response = client.post(
        "/analyze-log",
        json={
            "service_name": "",
            "log_snippet": "Some error",
            "environment": "prod",
        },
    )
    assert response.status_code == 422
