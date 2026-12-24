"""Property-based fuzz tests: random and markdown-shaped issue text must never break the bot's promises."""

from typing import Any
from unittest.mock import create_autospec

from hypothesis import given, settings
from hypothesis import strategies as st

from issue_quality_bot import main as bot
from issue_quality_bot.checker import Check, CheckResult, check_issue
from issue_quality_bot.github_client import GitHubClient
from issue_quality_bot.messages import build_comment

# Pieces of real bug reports, so the fuzzer reaches the parser's branches, not just plain words.
TOKENS = [
    "\n", " ", "\t", "\r\n", "### ", "**", "__", ":", "- ", "1. ", "2) ", "```", "```py", "~~~", "`",
    "<!-- ", " -->", "<details>", "<summary>", "![a](", ")", "http://x/a.png", "_No response_", "N/A",
    "Steps to reproduce", "Expected", "Actual", "Environment", "Logs", "Error:", "Traceback",
    "    at f (a.js:1:2)", "v1.2.3", "Windows", "should", "but I get", "expected", "## ", "[e.g. ",
]
markdownish = st.lists(st.sampled_from(TOKENS) | st.text(max_size=8), max_size=60).map("".join)
any_text = st.one_of(st.none(), st.text(), markdownish)
# Every comment the bot can ever post: fixed texts only, never a copy of what the reporter wrote.
POSSIBLE_COMMENTS = {
    build_comment(CheckResult(present=tuple(c for c in Check if c not in gone), missing=gone))
    for gone in [tuple(c for i, c in enumerate(Check) if mask >> i & 1) for mask in range(16)]
}


@settings(max_examples=500, deadline=None)
@given(title=any_text, body=any_text)
def test_checker_never_crashes_and_splits_every_check(title: str | None, body: str | None) -> None:
    result = check_issue(title, body)
    assert sorted(result.present + result.missing) == sorted(Check)
    assert list(result.missing) == [c for c in Check if c in result.missing]  # stable order


@settings(max_examples=500, deadline=None)
@given(body=markdownish, replies=st.lists(markdownish, max_size=3))
def test_replies_count_the_same_in_any_order(body: str, replies: list[str]) -> None:
    assert check_issue("", body, replies) == check_issue("", body, replies[::-1])


@settings(max_examples=500, deadline=None)
@given(body=markdownish)
def test_windows_line_endings_never_change_the_result(body: str) -> None:
    body = body.replace("\r", "")
    assert check_issue("", body.replace("\n", "\r\n")) == check_issue("", body)


@settings(max_examples=500, deadline=None)
@given(title=any_text, body=any_text, replies=st.lists(st.text() | markdownish, min_size=1, max_size=3))
def test_a_reply_never_makes_a_report_less_complete(title: str | None, body: str | None, replies: list[str]) -> None:
    assert set(check_issue(title, body, replies).missing) <= set(check_issue(title, body).missing)


@settings(max_examples=300, deadline=None)
@given(
    title=any_text,
    body=any_text,
    labels=st.lists(st.text(max_size=20) | st.sampled_from(["needs-info", "Ready-For-Triage", "bug"])),
    has_comment=st.booleans(),
    replies=st.lists(st.text() | markdownish, max_size=3),
)
def test_bot_posts_at_most_one_fixed_comment(
    title: str | None, body: str | None, labels: list[str], has_comment: bool, replies: list[str]
) -> None:
    client: Any = create_autospec(GitHubClient, instance=True)
    client.find_bot_comment.return_value = {"id": 1, "body": "old"} if has_comment else None
    client.comment_bodies_by.return_value = replies
    client.get_labels.return_value = labels
    client.unlabeled_by_person.return_value = False
    event = {
        "action": "edited",
        "issue": {
            "number": 7, "title": title, "body": body, "state": "open",
            "user": {"type": "User", "login": "someone"}, "labels": [{"name": n} for n in labels],
        },
    }
    bot.handle_event(event, client)

    writes = client.create_comment.call_args_list + client.update_comment.call_args_list
    assert len(writes) <= 1
    assert not (has_comment and client.create_comment.called)  # never a second comment
    for call in writes:
        assert call.args[1] in POSSIBLE_COMMENTS
    assert client.add_labels.call_count <= 1
