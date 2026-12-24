"""Entry point for the Action: check the issue from the event, then update its comment and labels.

Run inside GitHub Actions as `python -m issue_quality_bot.main`.
"""

import json
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import requests

from issue_quality_bot.checker import check_issue
from issue_quality_bot.github_client import DryRunClient, GitHubClient
from issue_quality_bot.messages import build_comment

NEEDS_INFO = "needs-info"
READY = "ready-for-triage"
LABELS = {  # default name -> (color, description), used when the bot has to create the label
    NEEDS_INFO: ("d93f0b", "The bug report is missing some details"),
    READY: ("0e8a16", "The bug report has everything needed for triage"),
}
SKIP_LABELS = frozenset({"question", "enhancement", "documentation"})  # not bug reports
ACTIONS = {"opened", "edited", "reopened", "labeled", "unlabeled"}  # `issues` events
COMMENT_ACTIONS = {"created", "edited"}  # `issue_comment` events: the reporter may answer in a reply


@dataclass(frozen=True)
class Settings:
    """What a repository can change through the action's inputs. The defaults are v1's behavior."""

    needs_info: str = NEEDS_INFO
    ready: str = READY
    skip_labels: frozenset[str] = SKIP_LABELS  # lowercase
    dry_run: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        """Read the action's inputs from `INPUT_*` variables; blank ones keep their default.

        Raises `ValueError` with a message for the log when the inputs make no sense.
        """
        skip = {name.strip().lower() for name in env.get("INPUT_SKIP_LABELS", "").split(",") if name.strip()}
        settings = cls(
            needs_info=env.get("INPUT_NEEDS_INFO_LABEL", "").strip() or NEEDS_INFO,
            ready=env.get("INPUT_READY_LABEL", "").strip() or READY,
            skip_labels=frozenset(skip) or SKIP_LABELS,
            dry_run=_flag(env.get("INPUT_DRY_RUN", "")),
        )
        if settings.needs_info.lower() == settings.ready.lower():
            raise ValueError("needs-info-label and ready-label must be different labels")
        if {settings.needs_info.lower(), settings.ready.lower()} & settings.skip_labels:
            raise ValueError("skip-labels can't include the needs-info or ready label")
        return settings


def _flag(value: str) -> bool:
    if value.strip().lower() not in ("", "true", "false"):
        raise ValueError(f"dry-run must be true or false, not {value.strip()!r}")
    return value.strip().lower() == "true"


def handle_event(event: dict[str, Any], client: GitHubClient, settings: Settings = Settings()) -> str:
    """Check the issue in an `issues` or `issue_comment` event and update the bot's comment and labels.

    Returns a one-line summary of what happened, for the log.
    """
    issue = event.get("issue")
    action = event.get("action")
    reply = event.get("comment")  # only in `issue_comment` events
    if action not in (ACTIONS if reply is None else COMMENT_ACTIONS) or not isinstance(issue, dict):
        return f"Skipped: not an issue event the bot handles (action={action!r})"
    number = issue.get("number")
    if not isinstance(number, int):
        return "Skipped: the event has no issue number"
    if issue.get("pull_request"):
        return f"Skipped #{number}: a pull request, not an issue"
    user = issue.get("user") or {}
    if user.get("type") == "Bot":
        return f"Skipped #{number}: opened by a bot ({user.get('login')})"
    if issue.get("state") != "open":
        return f"Skipped #{number}: the issue is {issue.get('state')}"
    if reply is not None and (reply.get("user") or {}).get("login") != user.get("login"):
        return f"Skipped #{number}: the comment is not by the reporter"
    payload_labels = {label.get("name", "").lower() for label in issue.get("labels") or []}
    if skip := sorted(settings.skip_labels & payload_labels):
        # Not a bug report (any more): make sure nothing of the bot's is left on it.
        removed = _step_back(number, client, settings)
        done = f"; removed the bot's {' and '.join(removed)}" if removed else ""
        return f"Skipped #{number}: labeled {', '.join(skip)}, so not a bug report{done}"
    changed = (event.get("label") or {}).get("name")
    # A label change matters only when it removes the issue's last "not a bug report" label.
    if action == "labeled" or action == "unlabeled" and (changed or "").lower() not in settings.skip_labels:
        return f"Skipped #{number}: the label {changed!r} changes nothing"

    # Fresh, not from the payload: that is a snapshot from when the event fired, and a run for an
    # earlier edit may have changed the labels since. Lowercase -> name as written ("Needs-Info").
    labels = {name.lower(): name for name in client.get_labels(number)}
    ours = [labels[name.lower()] for name in (settings.needs_info, settings.ready) if name.lower() in labels]
    if (reply is not None or action == "reopened") and not any(client.labeled_by_bot(number, name) for name in ours):
        # Otherwise a "thanks!" on any old issue, from before the bot was installed, would start the
        # questions. "Ready" counts too: this run may have replaced the queued run of an edit.
        return f"Skipped #{number}: the bot hasn't labeled this issue, so there is nothing to update"

    replies = client.comment_bodies_by(number, user["login"]) if user.get("login") else []
    result = check_issue(issue.get("title"), issue.get("body"), replies)
    if result.passed:
        add, remove, style = settings.ready, settings.needs_info, LABELS[READY]
    else:
        add, remove, style = settings.needs_info, settings.ready, LABELS[NEEDS_INFO]
    if (theirs := labels.get(remove.lower())) and not client.labeled_by_bot(number, theirs):
        # A person set the opposite label by hand: their call wins over the heuristic.
        return f"Skipped #{number}: {theirs!r} was added by a person, so the bot leaves this issue alone"
    if add.lower() not in labels and client.unlabeled_by_person(number, add):
        return f"Skipped #{number}: {add!r} was removed by a person, so the bot leaves this issue alone"

    # Labels first: if the comment then fails, the reporter's next edit or reply still gets checked.
    if add.lower() not in labels:
        client.ensure_label(add, *style)
        client.add_labels(number, [add])

    body = build_comment(result)
    comment = client.find_bot_comment(number)
    if comment is None:
        if not result.passed:  # never comment just to say "all good"
            client.create_comment(number, body)
    elif (comment.get("body") or "").replace("\r\n", "\n") != body:
        client.update_comment(comment["id"], body)

    if theirs:
        client.remove_label(number, theirs)

    return f"Checked #{number}: missing {', '.join(result.missing) or 'nothing'} -> {add}"


def _step_back(number: int, client: GitHubClient, settings: Settings) -> list[str]:
    """Remove the bot's comment and labels from an issue that isn't a bug report. Returns what went."""
    removed = []
    comment = client.find_bot_comment(number)
    if comment is not None:
        client.delete_comment(comment["id"])
        removed.append("comment")
    labels = {name.lower(): name for name in client.get_labels(number)}
    for ours in (settings.needs_info.lower(), settings.ready.lower()):
        if ours in labels and client.labeled_by_bot(number, labels[ours]):  # never a person's
            client.remove_label(number, labels[ours])
            removed.append(f"label {labels[ours]}")
    return removed


def main() -> int:
    """Run the bot from the GitHub Actions environment. Returns the process exit code."""
    env = {name: os.environ.get(name, "") for name in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_EVENT_PATH")}
    if missing := [name for name, value in env.items() if not value]:
        print(f"::error::Missing environment variable(s): {', '.join(missing)}. This runs inside GitHub Actions.")
        return 1
    try:
        with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
            event = json.load(file)
    except (OSError, ValueError) as error:
        print(f"::error::Could not read the event payload: {error}")
        return 1

    try:
        settings = Settings.from_env(os.environ)
    except ValueError as error:
        print(f"::error::Invalid action input: {error}")
        return 1

    api_url = os.environ.get("GITHUB_API_URL") or "https://api.github.com"
    client = (DryRunClient if settings.dry_run else GitHubClient)(env["GITHUB_TOKEN"], env["GITHUB_REPOSITORY"], api_url)
    try:
        summary = handle_event(event, client, settings)
    except requests.RequestException as error:
        response = error.response
        status = response.status_code if response is not None else None
        if status in (404, 410):  # deleted (e.g. spam) or transferred before this run started
            print(f"::warning::The issue is gone (HTTP {status}), probably deleted or transferred. Nothing to do.")
            return 0
        hint = " Check that the workflow has 'permissions: issues: write'." if status in (401, 403) else ""
        said = f" GitHub said: {response.text[:300]}" if response is not None and response.text else ""
        print(f"::error::GitHub API request failed: {error}.{hint}{said}")
        return 1

    if isinstance(client, DryRunClient):
        would = [f"Would {action}" for action in client.would] or ["Would change nothing"]
        summary = "\n\n".join([f"Dry run, nothing was changed. {summary}", *would])
    print(summary)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):  # shown on the run's page
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"### Issue quality bot\n\n{summary}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
