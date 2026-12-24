"""The GitHub REST API calls the bot needs. All network access lives in this module."""

from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from issue_quality_bot.messages import MARKER

Comment = dict[str, Any]


def _written_by_actions(comment: Comment) -> bool:
    """True if the job's own GITHUB_TOKEN wrote `comment`, meaning the GitHub Actions app did."""
    user = comment.get("user") or {}  # null for deleted accounts
    app = (comment.get("performed_via_github_app") or {}).get("slug")
    return user.get("type") == "Bot" and (user.get("login") == "github-actions[bot]" or app == "github-actions")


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
        # Ride out brief GitHub outages and rate limits, honoring Retry-After. POST is left out, so a
        # comment is never posted twice. PATCH only replaces a comment's text: safe to repeat.
        retry = Retry(
            total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False,
            allowed_methods=("GET", "DELETE", "PATCH"),
        )
        for prefix in ("https://", "http://"):
            self._session.mount(prefix, HTTPAdapter(max_retries=retry))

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

        It must contain the marker *and* be written by GitHub Actions: the token can edit anyone's
        comment, so a person's (or another app's) comment that quotes the marker is never picked.
        """
        for comment in self._pages(f"/issues/{issue_number}/comments"):
            if MARKER in (comment.get("body") or "") and _written_by_actions(comment):
                return comment
        return None

    def comment_bodies_by(self, issue_number: int, login: str) -> list[str]:
        """Return the text of every comment that `login` wrote on the issue, oldest first."""
        return [
            comment.get("body") or ""
            for comment in self._pages(f"/issues/{issue_number}/comments")
            if (comment.get("user") or {}).get("login") == login
        ]

    def labeled_by_bot(self, issue_number: int, name: str) -> bool:
        """True if a bot added label `name` to the issue most recently; False if a person did."""
        last = self._last_label_event(issue_number, name)
        # Any bot, not only GitHub Actions: label events carry no app, and logins may differ on GHES.
        return last.get("event") == "labeled" and (last.get("actor") or {}).get("type") == "Bot"

    def unlabeled_by_person(self, issue_number: int, name: str) -> bool:
        """True if label `name` was on the issue and a person, not a bot, took it off."""
        last = self._last_label_event(issue_number, name)
        return last.get("event") == "unlabeled" and (last.get("actor") or {}).get("type") != "Bot"

    def _last_label_event(self, issue_number: int, name: str) -> dict[str, Any]:
        """Return the latest event that added or removed label `name`, or {} if there is none."""
        last: dict[str, Any] = {}
        for event in self._pages(f"/issues/{issue_number}/events"):
            label = (event.get("label") or {}).get("name", "")
            if event.get("event") in ("labeled", "unlabeled") and label.lower() == name.lower():
                last = event
        return last

    def _pages(self, url: str) -> Iterator[dict[str, Any]]:
        """Yield every item of a paginated list endpoint, following the "next" links."""
        next_url: str | None = url
        params: dict[str, Any] | None = {"per_page": 100}
        while next_url:
            response = self._request("GET", next_url, params=params)
            yield from response.json()
            next_url = response.links.get("next", {}).get("url")
            params = None  # the "next" link already carries them

    def create_comment(self, issue_number: int, body: str) -> None:
        """Post a new comment on the issue."""
        self._request("POST", f"/issues/{issue_number}/comments", json={"body": body})

    def delete_comment(self, comment_id: int) -> None:
        """Delete a comment. One that is already gone is fine."""
        self._request("DELETE", f"/issues/comments/{comment_id}", allow=(404,))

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


class DryRunClient(GitHubClient):
    """Reads like `GitHubClient`, but makes no changes: it records each write in `would` instead.

    Lets a maintainer try the bot on real issues, even with only `issues: read`.
    """

    def __init__(self, token: str, repo: str, api_url: str = "https://api.github.com") -> None:
        """Same arguments as `GitHubClient`."""
        super().__init__(token, repo, api_url)
        self.would: list[str] = []

    def create_comment(self, issue_number: int, body: str) -> None:
        """Record the comment instead of posting it."""
        self.would.append(f"post this comment on #{issue_number}:\n\n{body}")

    def delete_comment(self, comment_id: int) -> None:
        """Record the deletion instead of making it."""
        self.would.append(f"delete its comment {comment_id}")

    def update_comment(self, comment_id: int, body: str) -> None:
        """Record the new text instead of saving it."""
        self.would.append(f"change its comment {comment_id} to:\n\n{body}")

    def ensure_label(self, name: str, color: str, description: str) -> None:
        """Do nothing: `add_labels` records the label."""

    def add_labels(self, issue_number: int, names: list[str]) -> None:
        """Record the labels instead of adding them."""
        self.would.append(f"add the label {', '.join(names)}")

    def remove_label(self, issue_number: int, name: str) -> None:
        """Record the removal instead of making it."""
        self.would.append(f"remove the label {name}")
