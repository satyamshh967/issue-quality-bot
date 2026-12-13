"""The GitHub REST API calls the bot needs. All network access lives in this module."""

from typing import Any
from urllib.parse import quote

import requests

from issue_quality_bot.messages import MARKER

Comment = dict[str, Any]


class GitHubClient:
    """Comments and labels on one repository's issues.

    Every method raises `requests.HTTPError` on an unexpected API response, so the caller can
    log one clear error.
    """

    def __init__(self, token: str, repo: str, api_url: str = "https://api.github.com") -> None:
        """`repo` is "owner/name"; `api_url` differs only on GitHub Enterprise Server."""
        self._base = f"{api_url.rstrip('/')}/repos/{repo}"
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "issue-quality-bot",
            }
        )

    def _request(
        self, method: str, url: str, allow: tuple[int, ...] = (), **kwargs: Any
    ) -> requests.Response:
        if not url.startswith("http"):
            url = self._base + url
        response = self._session.request(method, url, timeout=10, **kwargs)
        if response.status_code not in allow:
            response.raise_for_status()
        return response

    def find_bot_comment(self, issue_number: int) -> Comment | None:
        """Return the bot's own comment on the issue, or None.

        It must contain the marker *and* come from a bot account: the token can edit anyone's
        comment, so a human comment that quotes the marker must never be picked.
        """
        url: str | None = f"/issues/{issue_number}/comments"
        params: dict[str, Any] | None = {"per_page": 100}
        while url:
            response = self._request("GET", url, params=params)
            for comment in response.json():
                user = comment.get("user") or {}  # null for deleted accounts
                if MARKER in (comment.get("body") or "") and user.get("type") == "Bot":
                    return comment
            url = response.links.get("next", {}).get("url")
            params = None  # the "next" link already carries them
        return None

    def create_comment(self, issue_number: int, body: str) -> None:
        """Post a new comment on the issue."""
        self._request("POST", f"/issues/{issue_number}/comments", json={"body": body})

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the text of an existing comment."""
        self._request("PATCH", f"/issues/comments/{comment_id}", json={"body": body})

    def ensure_label(self, name: str, color: str, description: str) -> None:
        """Create the label in the repository. Does nothing if it already exists."""
        response = self._request(
            "POST",
            "/labels",
            allow=(422,),
            json={"name": name, "color": color, "description": description},
        )
        errors = response.json().get("errors", []) if response.status_code == 422 else []
        if response.status_code == 422 and not any(e.get("code") == "already_exists" for e in errors):
            response.raise_for_status()

    def get_labels(self, issue_number: int) -> list[str]:
        """Return the names of the issue's labels as they are right now (an issue has at most 100)."""
        response = self._request("GET", f"/issues/{issue_number}/labels", params={"per_page": 100})
        return [label["name"] for label in response.json()]

    def add_labels(self, issue_number: int, names: list[str]) -> None:
        """Add labels to the issue, keeping the ones it already has."""
        self._request("POST", f"/issues/{issue_number}/labels", json={"labels": names})

    def remove_label(self, issue_number: int, name: str) -> None:
        """Remove a label from the issue. Does nothing if the issue doesn't have it."""
        self._request("DELETE", f"/issues/{issue_number}/labels/{quote(name, safe='')}", allow=(404,))
