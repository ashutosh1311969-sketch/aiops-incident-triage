"""GitHub commit collector for recent repository changes."""

import logging

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


async def collect_recent_commits(
    settings: Settings,
    limit: int = 5,
    client: httpx.AsyncClient | None = None,
) -> list[str]:
    """Fetch recent commit summaries from GITHUB_REPO via GitHub REST API."""
    repo = settings.github_repo.strip()
    if not repo or repo == "owner/repo":
        return []

    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_token.strip():
        headers["Authorization"] = f"Bearer {settings.github_token.strip()}"

    url = f"https://api.github.com/repos/{repo}/commits"
    params = {"per_page": limit}

    async def _fetch(http_client: httpx.AsyncClient) -> list[str]:
        response = await http_client.get(url, headers=headers, params=params, timeout=10.0)
        response.raise_for_status()
        commits: list[str] = []
        for item in response.json()[:limit]:
            sha = str(item.get("sha", ""))[:7]
            commit_obj = item.get("commit", {})
            message = str(commit_obj.get("message", "")).splitlines()[0]
            author = commit_obj.get("author", {}).get("name", "unknown")
            commits.append(f"{sha} ({author}): {message}")
        return commits

    try:
        if client is not None:
            return await _fetch(client)
        async with httpx.AsyncClient() as async_client:
            return await _fetch(async_client)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Failed to fetch recent commits from %s: %s", repo, exc)
        return []
