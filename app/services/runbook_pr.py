"""Automated GitHub Pull Request generator for incident runbooks."""

import base64
import logging
import re
from datetime import UTC, datetime

import httpx

from app.config import Settings
from app.schemas import TriageReport

logger = logging.getLogger(__name__)


def _sanitize_alertname(alertname: str) -> str:
    """Convert an alertname into a safe branch/file slug."""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", alertname.strip()).strip("-")
    return slug or "incident"


async def create_runbook_pr(
    alertname: str,
    report: TriageReport,
    settings: Settings,
    client: httpx.AsyncClient | None = None,
) -> str | None:
    """Create a branch, commit runbooks/<alertname>.md, and open a GitHub PR."""
    token = settings.github_token.strip()
    repo = settings.github_repo.strip()
    if not token or not repo or repo == "owner/repo":
        logger.info("GITHUB_TOKEN or GITHUB_REPO not configured; skipping runbook PR.")
        return None

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
    }
    base_url = f"https://api.github.com/repos/{repo}"
    slug = _sanitize_alertname(alertname)
    timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    branch_name = f"runbook/{slug}-{timestamp}"
    file_path = f"runbooks/{slug}.md"

    async def _run(http_client: httpx.AsyncClient) -> str | None:
        ref_resp = await http_client.get(
            f"{base_url}/git/ref/heads/{settings.github_base_branch}",
            headers=headers,
            timeout=10.0,
        )
        ref_resp.raise_for_status()
        base_sha = ref_resp.json()["object"]["sha"]

        create_ref_resp = await http_client.post(
            f"{base_url}/git/refs",
            headers=headers,
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            timeout=10.0,
        )
        create_ref_resp.raise_for_status()

        existing_sha: str | None = None
        get_file_resp = await http_client.get(
            f"{base_url}/contents/{file_path}",
            headers=headers,
            params={"ref": branch_name},
            timeout=10.0,
        )
        if get_file_resp.status_code == 200:
            existing_sha = get_file_resp.json().get("sha")

        encoded_content = base64.b64encode(report.runbook_markdown.encode("utf-8")).decode("ascii")
        commit_body: dict[str, object] = {
            "message": f"docs(runbooks): update runbook for {alertname}",
            "content": encoded_content,
            "branch": branch_name,
        }
        if existing_sha:
            commit_body["sha"] = existing_sha

        put_resp = await http_client.put(
            f"{base_url}/contents/{file_path}",
            headers=headers,
            json=commit_body,
            timeout=10.0,
        )
        put_resp.raise_for_status()

        pr_resp = await http_client.post(
            f"{base_url}/pulls",
            headers=headers,
            json={
                "title": f"docs(runbooks): add/update triage runbook for {alertname}",
                "head": branch_name,
                "base": settings.github_base_branch,
                "body": (
                    f"Automated AIOps triage runbook update for **{alertname}**.\n\n"
                    f"- **Severity**: `{report.severity}`\n"
                    f"- **Error Type**: `{report.error_type}`\n"
                    f"- **Root Cause**: {report.root_cause}\n"
                ),
            },
            timeout=10.0,
        )
        pr_resp.raise_for_status()
        return str(pr_resp.json().get("html_url", "")) or None

    try:
        if client is not None:
            return await _run(client)
        async with httpx.AsyncClient() as async_client:
            return await _run(async_client)
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.warning("Failed to open runbook PR for %s: %s", alertname, exc)
        return None
