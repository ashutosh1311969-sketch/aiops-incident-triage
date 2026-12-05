"""Notification service for posting triage summaries to Slack and Discord."""

import logging

import httpx

from app.config import Settings
from app.schemas import TriageReport

logger = logging.getLogger(__name__)


def _format_summary_text(
    alertname: str,
    namespace: str,
    pod: str,
    report: TriageReport,
    runbook_pr_url: str | None = None,
) -> str:
    """Format a concise plain-text/Markdown summary card for webhooks."""
    steps = "\n".join(f"- {step}" for step in report.remediation_steps)
    lines = [
        f"*AIOps Incident Triage: {alertname}*",
        (
            f"*Target:* `{namespace}/{pod}` | *Severity:* `{report.severity.upper()}` | "
            f"*Error:* `{report.error_type}` ({report.confidence_score:.0%})"
        ),
        f"*Root Cause:* {report.root_cause}",
        f"*Remediation Steps:*\n{steps}",
    ]
    if runbook_pr_url:
        lines.append(f"*Runbook PR:* {runbook_pr_url}")
    return "\n".join(lines)


async def send_triage_notifications(
    alertname: str,
    namespace: str,
    pod: str,
    report: TriageReport,
    settings: Settings,
    runbook_pr_url: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[str]:
    """Send triage report cards to configured Slack and Discord webhooks."""
    summary = _format_summary_text(alertname, namespace, pod, report, runbook_pr_url)
    targets: list[tuple[str, str, dict[str, str]]] = []

    if settings.slack_webhook_url.strip():
        targets.append(("slack", settings.slack_webhook_url.strip(), {"text": summary}))
    if settings.discord_webhook_url.strip():
        targets.append(("discord", settings.discord_webhook_url.strip(), {"content": summary}))

    if not targets:
        logger.info("No Slack or Discord webhook URLs configured; skipping notification.")
        return []

    sent: list[str] = []

    async def _dispatch(http_client: httpx.AsyncClient) -> None:
        for channel, url, payload in targets:
            try:
                response = await http_client.post(url, json=payload, timeout=10.0)
                response.raise_for_status()
                sent.append(channel)
            except httpx.HTTPError as exc:
                logger.warning("Failed to send %s notification: %s", channel, exc)

    if client is not None:
        await _dispatch(client)
    else:
        async with httpx.AsyncClient() as async_client:
            await _dispatch(async_client)

    return sent
