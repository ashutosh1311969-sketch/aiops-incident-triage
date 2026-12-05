"""Unit tests for Milestone 2 webhook, collectors, notifier, and runbook PR services."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
from app.schemas import TriageReport
from app.services.git_collector import collect_recent_commits
from app.services.k8s_collector import PodContext, collect_pod_context
from app.services.notifier import send_triage_notifications
from app.services.runbook_pr import create_runbook_pr

SAMPLE_REPORT = TriageReport(
    error_type="High5xxErrorRate",
    severity="critical",
    root_cause=(
        "The demo-app service is returning HTTP 500 responses on /trigger-error due to a "
        "simulated upstream database timeout."
    ),
    confidence_score=0.92,
    remediation_steps=[
        "kubectl logs -n aiops deployment/demo-app --tail=50",
        "kubectl describe pod -l app=demo-app -n aiops",
    ],
    runbook_markdown="## High5xxErrorRate\n\nInspect pod logs and recent deployments.\n",
)


@pytest.mark.asyncio
async def test_k8s_collector_reads_logs_and_events() -> None:
    """collect_pod_context should return pod logs and formatted events via CoreV1Api."""
    mock_api = MagicMock()
    mock_api.read_namespaced_pod_log.return_value = "ERROR: upstream database timeout"
    mock_api.list_namespaced_event.return_value = SimpleNamespace(
        items=[SimpleNamespace(type="Warning", reason="BackOff", message="Back-off restarting")]
    )

    ctx = await collect_pod_context("aiops", "demo-app-123", tail_lines=50, api=mock_api)

    assert "upstream database timeout" in ctx.logs
    assert ctx.events == ["[Warning] BackOff: Back-off restarting"]
    mock_api.read_namespaced_pod_log.assert_called_once_with(
        name="demo-app-123", namespace="aiops", tail_lines=50
    )


@pytest.mark.asyncio
async def test_git_collector_returns_recent_commits() -> None:
    """collect_recent_commits should parse commit summaries from GitHub REST API."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = [
        {
            "sha": "5ff7bea123456",
            "commit": {"message": "feat: add db pool\n\nmore", "author": {"name": "ashu"}},
        }
    ]
    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.get = AsyncMock(return_value=mock_response)

    settings = Settings(github_repo="ashu/aiops-incident-triage", github_token="ghp_test")
    commits = await collect_recent_commits(settings, limit=5, client=mock_client)

    assert commits == ["5ff7bea (ashu): feat: add db pool"]


@pytest.mark.asyncio
async def test_notifier_sends_to_slack_and_discord() -> None:
    """send_triage_notifications should dispatch to configured Slack and Discord webhooks."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.post = AsyncMock(return_value=mock_response)

    settings = Settings(
        slack_webhook_url="https://hooks.slack.com/services/T/B/X",
        discord_webhook_url="https://discord.com/api/webhooks/1/2",
    )
    sent = await send_triage_notifications(
        alertname="High5xxErrorRate",
        namespace="aiops",
        pod="demo-app-123",
        report=SAMPLE_REPORT,
        settings=settings,
        runbook_pr_url="https://github.com/org/repo/pull/1",
        client=mock_client,
    )

    assert sent == ["slack", "discord"]
    assert mock_client.post.await_count == 2


@pytest.mark.asyncio
async def test_create_runbook_pr_opens_pull_request() -> None:
    """create_runbook_pr should create a branch, commit runbook file, and open a PR."""
    ref_resp = MagicMock(status_code=200)
    ref_resp.raise_for_status = MagicMock()
    ref_resp.json.return_value = {"object": {"sha": "abc123"}}

    get_file_resp = MagicMock(status_code=404)

    post_ref_resp = MagicMock(status_code=201)
    post_ref_resp.raise_for_status = MagicMock()

    put_resp = MagicMock(status_code=201)
    put_resp.raise_for_status = MagicMock()

    pr_resp = MagicMock(status_code=201)
    pr_resp.raise_for_status = MagicMock()
    pr_resp.json.return_value = {"html_url": "https://github.com/org/repo/pull/42"}

    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.get = AsyncMock(side_effect=[ref_resp, get_file_resp])
    mock_client.post = AsyncMock(side_effect=[post_ref_resp, pr_resp])
    mock_client.put = AsyncMock(return_value=put_resp)

    settings = Settings(github_token="ghp_test", github_repo="org/repo", github_base_branch="main")
    pr_url = await create_runbook_pr("High5xxErrorRate", SAMPLE_REPORT, settings, client=mock_client)

    assert pr_url == "https://github.com/org/repo/pull/42"


def test_alertmanager_webhook_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /webhook/alertmanager should triage firing alerts and skip resolved ones."""
    monkeypatch.setattr(
        "app.main.collect_pod_context",
        AsyncMock(return_value=PodContext(logs="ERROR 500", events=["[Warning] Unhealthy"])),
    )
    monkeypatch.setattr(
        "app.main.collect_recent_commits",
        AsyncMock(return_value=["5ff7bea (ashu): init"]),
    )
    monkeypatch.setattr(
        "app.main.analyze_incident",
        AsyncMock(return_value=SAMPLE_REPORT),
    )
    monkeypatch.setattr(
        "app.main.create_runbook_pr",
        AsyncMock(return_value="https://github.com/org/repo/pull/99"),
    )
    monkeypatch.setattr(
        "app.main.send_triage_notifications",
        AsyncMock(return_value=["slack"]),
    )

    app.dependency_overrides[get_settings] = lambda: Settings(gemini_api_key="test-key")
    try:
        client = TestClient(app)
        response = client.post(
            "/webhook/alertmanager",
            json={
                "version": "4",
                "status": "firing",
                "alerts": [
                    {
                        "status": "firing",
                        "labels": {
                            "alertname": "High5xxErrorRate",
                            "namespace": "aiops",
                            "pod": "demo-app-xyz",
                        },
                        "annotations": {"summary": "High 5xx error rate"},
                    },
                    {
                        "status": "resolved",
                        "labels": {"alertname": "OldAlert", "namespace": "aiops"},
                    },
                ],
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["processed"] == 1
        assert body["results"][0]["alertname"] == "High5xxErrorRate"
        assert body["results"][0]["notifications_sent"] == ["slack"]
        assert body["results"][0]["runbook_pr_url"] == "https://github.com/org/repo/pull/99"
    finally:
        app.dependency_overrides.clear()
