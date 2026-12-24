import json
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec

import pytest
import requests
import responses

from issue_quality_bot import main as bot
from issue_quality_bot.github_client import GitHubClient
from issue_quality_bot.messages import MARKER

FIXTURES = Path(__file__).parent / "fixtures"
GOOD = (FIXTURES / "good_issue_form.md").read_text(encoding="utf-8")
BAD = "It doesn't work."


def event(
    body: str | None = BAD,
    action: str = "opened",
    labels: tuple[str, ...] = (),
    user_type: str = "User",
    state: str = "open",
) -> dict[str, Any]:
    return {
        "action": action,
        "issue": {
            "number": 3,
            "title": "Something broke",
            "body": body,
            "state": state,
            "user": {"login": "reporter", "type": user_type},
            "labels": [{"name": name} for name in labels],
        },
    }


@pytest.fixture
def client() -> Any:
    # Autospec: calls with the wrong method names or arguments fail, like the real client would.
    fake = create_autospec(GitHubClient, instance=True)
    fake.find_bot_comment.return_value = None
    fake.comment_bodies_by.return_value = []  # the reporter's replies
    fake.get_labels.return_value = []  # labels on the issue now, as the API reports them
    fake.labeled_by_bot.return_value = True  # labels were added by the bot unless a test says not
    fake.unlabeled_by_person.return_value = False
    return fake


# --- incomplete reports -----------------------------------------------------------------------


def test_new_incomplete_issue_gets_a_comment_and_needs_info(client: Any) -> None:
    summary = bot.handle_event(event(), client)

    client.create_comment.assert_called_once()
    number, body = client.create_comment.call_args.args
    assert number == 3 and body.startswith(MARKER)
    client.ensure_label.assert_called_once_with("needs-info", *bot.LABELS["needs-info"])
    client.add_labels.assert_called_once_with(3, ["needs-info"])
    client.remove_label.assert_not_called()
    assert summary.startswith("Checked #3: missing steps_to_reproduce")


def test_existing_comment_is_updated_not_duplicated(client: Any) -> None:
    client.find_bot_comment.return_value = {"id": 99, "body": f"{MARKER}\nold text"}
    client.get_labels.return_value = ["needs-info"]
    bot.handle_event(event(action="edited"), client)

    client.create_comment.assert_not_called()
    client.update_comment.assert_called_once()
    assert client.update_comment.call_args.args[0] == 99
    client.add_labels.assert_not_called()  # already has needs-info


def test_unchanged_result_makes_no_writes(client: Any) -> None:
    bot.handle_event(event(), client)
    posted = client.create_comment.call_args.args[1]
    client.reset_mock()

    # GitHub may hand the body back with Windows line endings.
    client.find_bot_comment.return_value = {"id": 99, "body": posted.replace("\n", "\r\n")}
    client.get_labels.return_value = ["needs-info"]
    bot.handle_event(event(action="edited"), client)

    assert [c[0] for c in client.method_calls] == ["get_labels", "comment_bodies_by", "find_bot_comment"]  # reads only


def test_report_that_loses_details_goes_back_to_needs_info(client: Any) -> None:
    client.get_labels.return_value = ["ready-for-triage"]
    bot.handle_event(event(action="edited"), client)
    client.add_labels.assert_called_once_with(3, ["needs-info"])
    client.remove_label.assert_called_once_with(3, "ready-for-triage")


def test_labels_come_from_the_api_not_the_stale_payload(client: Any) -> None:
    # Regression, seen live: an edit 2 s after opening queued a second run whose payload still
    # listed the labels from before the first run, so `ready-for-triage` was never removed.
    client.get_labels.return_value = ["ready-for-triage"]  # added by the run for "opened"
    bot.handle_event(event(action="edited", labels=()), client)  # payload snapshot: no labels yet
    client.remove_label.assert_called_once_with(3, "ready-for-triage")

    client.reset_mock()
    client.find_bot_comment.return_value = None
    client.get_labels.return_value = []  # the run for an earlier edit removed it
    bot.handle_event(event(action="edited", labels=("needs-info",)), client)
    client.add_labels.assert_called_once_with(3, ["needs-info"])


# --- complete reports -------------------------------------------------------------------------


def test_complete_new_issue_is_labeled_without_a_comment(client: Any) -> None:
    summary = bot.handle_event(event(body=GOOD), client)

    client.create_comment.assert_not_called()
    client.update_comment.assert_not_called()
    client.add_labels.assert_called_once_with(3, ["ready-for-triage"])
    assert summary == "Checked #3: missing nothing -> ready-for-triage"


def test_the_title_is_checked_too(client: Any) -> None:
    payload = event()
    payload["issue"]["title"] = "TypeError: x is undefined on Windows 11"
    assert bot.handle_event(payload, client) == "Checked #3: missing steps_to_reproduce, expected_vs_actual -> needs-info"


def test_fixed_issue_gets_thanks_and_label_swap(client: Any) -> None:
    client.find_bot_comment.return_value = {"id": 99, "body": f"{MARKER}\nplease add..."}
    client.get_labels.return_value = ["needs-info", "bug"]
    bot.handle_event(event(body=GOOD, action="edited"), client)

    comment_id, body = client.update_comment.call_args.args
    assert comment_id == 99 and "ready for triage" in body
    client.add_labels.assert_called_once_with(3, ["ready-for-triage"])
    client.remove_label.assert_called_once_with(3, "needs-info")


def test_label_names_match_case_insensitively(client: Any) -> None:
    client.get_labels.return_value = ["Needs-Info", "Ready-For-Triage"]
    bot.handle_event(event(body=GOOD, action="edited"), client)

    client.add_labels.assert_not_called()  # "Ready-For-Triage" already counts
    client.remove_label.assert_called_once_with(3, "Needs-Info")  # removed under its real name


@pytest.mark.parametrize(
    ("body", "human_label"),
    [(GOOD, "Needs-Info"), (BAD, "ready-for-triage")],
)
def test_a_label_set_by_a_person_wins(client: Any, body: str, human_label: str) -> None:
    # A maintainer asked for more (needs-info) on a complete report, or accepted (ready-for-triage)
    # a report the heuristic finds incomplete: the bot must not undo it, comment or relabel.
    client.get_labels.return_value = [human_label]
    client.labeled_by_bot.return_value = False
    summary = bot.handle_event(event(body=body, action="edited"), client)

    assert [c[0] for c in client.method_calls] == ["get_labels", "comment_bodies_by", "labeled_by_bot"]
    assert f"{human_label!r} was added by a person" in summary


@pytest.mark.parametrize(("body", "removed"), [(BAD, "needs-info"), (GOOD, "ready-for-triage")])
def test_a_label_removed_by_a_person_stays_off(client: Any, body: str, removed: str) -> None:
    # Regression: a maintainer accepted the report by removing needs-info, and the next edit undid it.
    client.unlabeled_by_person.return_value = True
    summary = bot.handle_event(event(body=body, action="edited"), client)

    client.unlabeled_by_person.assert_called_once_with(3, removed)
    assert [c[0] for c in client.method_calls] == ["get_labels", "comment_bodies_by", "unlabeled_by_person"]
    assert f"{removed!r} was removed by a person" in summary


# --- replies from the reporter ----------------------------------------------------------------


def comment_event(login: str = "reporter", action: str = "created") -> dict[str, Any]:
    return {**event(), "action": action, "comment": {"id": 50, "user": {"login": login, "type": "User"}}}


def test_details_given_in_a_reply_complete_the_report(client: Any) -> None:
    client.find_bot_comment.return_value = {"id": 99, "body": f"{MARKER}\nplease add..."}
    client.get_labels.return_value = ["needs-info"]
    client.comment_bodies_by.return_value = [GOOD]
    summary = bot.handle_event(comment_event(), client)

    client.comment_bodies_by.assert_called_once_with(3, "reporter")
    assert "ready for triage" in client.update_comment.call_args.args[1]
    client.remove_label.assert_called_once_with(3, "needs-info")
    assert summary == "Checked #3: missing nothing -> ready-for-triage"


@pytest.mark.parametrize("payload", [comment_event(), event(action="reopened")])
@pytest.mark.parametrize(
    ("labels", "by_bot"),
    [
        (["bug"], True),  # an old issue the bot never checked, or a maintainer removed needs-info
        (["needs-info"], False),  # a maintainer is asking for something, not the bot
        (["ready-for-triage"], False),  # a maintainer accepted it
    ],
)
def test_replies_and_reopening_matter_only_where_the_bot_set_a_label(
    client: Any, payload: dict[str, Any], labels: list[str], by_bot: bool
) -> None:
    client.get_labels.return_value = labels
    client.labeled_by_bot.return_value = by_bot
    client.comment_bodies_by.return_value = ["Thanks! I got an error too"]

    assert "the bot hasn't labeled this issue" in bot.handle_event(payload, client)
    assert {c[0] for c in client.method_calls} <= {"get_labels", "labeled_by_bot"}


def test_an_edited_reply_is_checked_again(client: Any) -> None:
    client.get_labels.return_value = ["needs-info"]
    assert bot.handle_event(comment_event(action="edited"), client).startswith("Checked #3")


def test_chat_on_a_complete_report_changes_nothing(client: Any) -> None:
    client.get_labels.return_value = ["ready-for-triage"]
    client.comment_bodies_by.return_value = ["Thanks! I got an error too"]
    payload = {**comment_event(), "issue": event(body=GOOD)["issue"]}

    assert bot.handle_event(payload, client).endswith("-> ready-for-triage")
    assert {c[0] for c in client.method_calls} == {"get_labels", "labeled_by_bot", "comment_bodies_by", "find_bot_comment"}


def test_a_reply_checks_an_edit_whose_own_run_was_replaced_in_the_queue(client: Any) -> None:
    client.get_labels.return_value = ["ready-for-triage"]  # from before the edit removed the details
    client.comment_bodies_by.return_value = ["Any news?"]
    bot.handle_event(comment_event(), client)
    client.add_labels.assert_called_once_with(3, ["needs-info"])
    client.remove_label.assert_called_once_with(3, "ready-for-triage")


def test_a_failed_comment_leaves_needs_info_so_a_reply_still_gets_checked(client: Any) -> None:
    client.create_comment.side_effect = requests.HTTPError("502 Bad Gateway")
    with pytest.raises(requests.HTTPError):
        bot.handle_event(event(), client)
    client.add_labels.assert_called_once_with(3, ["needs-info"])


def test_an_edit_still_counts_earlier_replies(client: Any) -> None:
    client.comment_bodies_by.return_value = [GOOD]
    bot.handle_event(event(action="edited"), client)
    client.add_labels.assert_called_once_with(3, ["ready-for-triage"])


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (comment_event(login="maintainer"), "the comment is not by the reporter"),
        (comment_event(action="deleted"), "not an issue event the bot handles"),
        (comment_event(action="opened"), "not an issue event the bot handles"),
        ({**comment_event(), "issue": {**event()["issue"], "pull_request": {"url": "x"}}}, "a pull request"),
    ],
)
def test_other_comments_are_ignored(client: Any, payload: dict[str, Any], reason: str) -> None:
    assert reason in bot.handle_event(payload, client)
    assert client.method_calls == []


# --- relabeled as not a bug -------------------------------------------------------------------


def test_labeling_as_question_removes_the_bots_comment_and_labels(client: Any) -> None:
    client.find_bot_comment.return_value = {"id": 99, "body": MARKER}
    client.get_labels.return_value = ["Question", "needs-info", "ready-for-triage"]
    client.labeled_by_bot.side_effect = lambda number, name: name == "needs-info"  # a person added ready
    payload = {**event(action="labeled", labels=("Question", "needs-info")), "label": {"name": "Question"}}

    summary = bot.handle_event(payload, client)

    client.delete_comment.assert_called_once_with(99)
    client.remove_label.assert_called_once_with(3, "needs-info")  # the person's label stays
    client.create_comment.assert_not_called()
    assert summary == (
        "Skipped #3: labeled question, so not a bug report; removed the bot's comment and label needs-info"
    )


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (event(labels=("Question",)), "labeled question"),
        (event(action="edited", labels=("enhancement", "bug")), "labeled enhancement"),
        # The run for "labeled" may never happen: a later event's run can replace it in the queue.
        ({**event(action="labeled", labels=("question", "bug")), "label": {"name": "bug"}}, "labeled question"),
    ],
)
def test_issues_with_a_skip_label_are_only_read(client: Any, payload: dict[str, Any], reason: str) -> None:
    summary = bot.handle_event(payload, client)
    assert reason in summary and summary.endswith("so not a bug report")
    assert [c[0] for c in client.method_calls] == ["find_bot_comment", "get_labels"]


# --- settings from the action's inputs --------------------------------------------------------


def test_blank_inputs_keep_v1_behavior() -> None:
    assert bot.Settings.from_env({"INPUT_SKIP_LABELS": " , ", "INPUT_READY_LABEL": " "}) == bot.Settings()


def test_inputs_are_read_and_trimmed() -> None:
    settings = bot.Settings.from_env(
        {"INPUT_NEEDS_INFO_LABEL": " status: needs info ", "INPUT_READY_LABEL": "triage", "INPUT_SKIP_LABELS": "Feature, docs"}
    )
    assert settings == bot.Settings("status: needs info", "triage", frozenset({"feature", "docs"}))


@pytest.mark.parametrize(
    "env",
    [
        {"INPUT_NEEDS_INFO_LABEL": "Triage", "INPUT_READY_LABEL": "triage"},
        {"INPUT_SKIP_LABELS": "question, Needs-Info"},
    ],
)
def test_inputs_that_make_no_sense_are_refused(env: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        bot.Settings.from_env(env)


CUSTOM = bot.Settings("status: needs info", "status: triage", frozenset({"kind/feature"}))


def test_custom_labels_are_used(client: Any) -> None:
    client.get_labels.return_value = ["Status: Triage"]
    summary = bot.handle_event(event(action="edited"), client, CUSTOM)

    client.ensure_label.assert_called_once_with("status: needs info", *bot.LABELS["needs-info"])
    client.add_labels.assert_called_once_with(3, ["status: needs info"])
    client.remove_label.assert_called_once_with(3, "Status: Triage")
    assert summary.endswith("-> status: needs info")


def test_custom_skip_labels_replace_the_defaults(client: Any) -> None:
    assert "so not a bug report" in bot.handle_event(event(labels=("kind/feature",)), client, CUSTOM)
    client.reset_mock()
    assert bot.handle_event(event(labels=("question",)), client, CUSTOM).startswith("Checked #3")


def test_main_refuses_invalid_inputs(
    actions_env: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INPUT_READY_LABEL", "needs-info")
    assert bot.main() == 1
    assert "::error::Invalid action input: needs-info-label and ready-label" in capsys.readouterr().out
    actions_env.get_labels.assert_not_called()


# --- reopened, or no longer "not a bug" ------------------------------------------------------


def test_a_reopened_issue_that_lacked_details_is_checked(client: Any) -> None:
    client.get_labels.return_value = ["needs-info"]
    assert bot.handle_event(event(action="reopened"), client).startswith("Checked #3")


def test_removing_the_last_skip_label_checks_the_issue(client: Any) -> None:
    payload = {**event(action="unlabeled", labels=("bug",)), "label": {"name": "Question"}}
    assert bot.handle_event(payload, client).startswith("Checked #3")
    client.create_comment.assert_called_once()


def test_removing_one_of_two_skip_labels_keeps_skipping(client: Any) -> None:
    payload = {**event(action="unlabeled", labels=("enhancement",)), "label": {"name": "question"}}
    assert "so not a bug report" in bot.handle_event(payload, client)
    client.create_comment.assert_not_called()


# --- skipped events ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (event(user_type="Bot"), "opened by a bot"),
        (event(state="closed"), "the issue is closed"),
        (event(action="closed"), "not an issue event the bot handles"),
        ({"action": "opened"}, "not an issue event the bot handles"),
        ({**event(action="labeled"), "label": {"name": "bug"}}, "the label 'bug' changes nothing"),
        ({**event(action="unlabeled"), "label": {"name": "bug"}}, "the label 'bug' changes nothing"),
        ({**event(action="unlabeled")}, "the label None changes nothing"),
        ({"action": "opened", "issue": {"title": "no number"}}, "no issue number"),
    ],
)
def test_skipped_events_make_no_api_calls(client: Any, payload: dict[str, Any], reason: str) -> None:
    assert reason in bot.handle_event(payload, client)
    assert client.method_calls == []


# --- main(): environment, payload and errors --------------------------------------------------


@pytest.fixture
def actions_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: Any) -> Any:
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event()), encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    monkeypatch.setenv("GITHUB_REPOSITORY", "octo/app")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    monkeypatch.setattr(bot, "GitHubClient", lambda *args: client)
    return client


def test_main_runs_the_bot(actions_env: Any, capsys: pytest.CaptureFixture[str]) -> None:
    assert bot.main() == 0
    assert "Checked #3" in capsys.readouterr().out


def test_main_reports_missing_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_EVENT_PATH"):
        monkeypatch.delenv(name, raising=False)
    assert bot.main() == 1
    assert "::error::Missing environment variable(s): GITHUB_TOKEN" in capsys.readouterr().out


def test_main_reports_unreadable_payload(
    actions_env: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(tmp_path / "broken.json"))
    assert bot.main() == 1
    assert "::error::Could not read the event payload" in capsys.readouterr().out


def test_main_hints_at_permissions_on_403(actions_env: Any, capsys: pytest.CaptureFixture[str]) -> None:
    response = requests.Response()
    response.status_code = 403
    response._content = b'{"message":"Resource not accessible by integration"}'
    actions_env.create_comment.side_effect = requests.HTTPError("403 Forbidden", response=response)
    assert bot.main() == 1
    out = capsys.readouterr().out
    assert "permissions: issues: write" in out
    assert "Resource not accessible by integration" in out  # GitHub's reason, e.g. vs a rate limit


@pytest.mark.parametrize("status", [404, 410])
def test_main_treats_a_deleted_issue_as_nothing_to_do(
    actions_env: Any, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    response = requests.Response()
    response.status_code = status
    actions_env.get_labels.side_effect = requests.HTTPError("Gone", response=response)
    assert bot.main() == 0
    assert f"::warning::The issue is gone (HTTP {status})" in capsys.readouterr().out


def test_main_uses_the_enterprise_api_url(actions_env: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setenv("GITHUB_API_URL", "https://ghe.example/api/v3")
    monkeypatch.setattr(bot, "GitHubClient", lambda *args: seen.extend(args) or actions_env)
    assert bot.main() == 0
    assert seen == ["t0ken", "octo/app", "https://ghe.example/api/v3"]


def test_main_reports_network_errors(actions_env: Any, capsys: pytest.CaptureFixture[str]) -> None:
    actions_env.find_bot_comment.side_effect = requests.ConnectionError("connection refused")
    assert bot.main() == 1
    out = capsys.readouterr().out
    assert "::error::GitHub API request failed: connection refused" in out
    assert "permissions" not in out


# --- dry run and the run summary --------------------------------------------------------------


def test_main_writes_the_verdict_to_the_run_summary(
    actions_env: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert bot.main() == 0
    assert "Checked #3: missing steps_to_reproduce" in summary.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("body", "expected"),
    [(BAD, "Would add the label needs-info"), (GOOD, "Would add the label ready-for-triage")],
)
def test_dry_run_reads_the_real_api_and_only_reports_what_it_would_do(
    actions_env: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    body: str,
    expected: str,
) -> None:
    (tmp_path / "event.json").write_text(json.dumps(event(body=body)), encoding="utf-8")
    monkeypatch.setenv("INPUT_DRY_RUN", "True")
    repo = "https://api.github.com/repos/octo/app/issues/3"
    with responses.RequestsMock() as api:  # only reads are registered: any write would fail
        api.get(f"{repo}/comments", json=[])  # the reporter's replies
        api.get(f"{repo}/comments", json=[])  # the bot's own comment
        api.get(f"{repo}/labels", json=[])
        api.get(f"{repo}/events", json=[])
        assert bot.main() == 0

    out = capsys.readouterr().out
    assert out.startswith("Dry run, nothing was changed. Checked #3") and expected in out
    assert actions_env.method_calls == []  # the patched writing client was never used


def test_dry_run_that_changes_nothing_says_so(
    actions_env: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INPUT_DRY_RUN", "true")
    monkeypatch.setattr(bot, "handle_event", lambda *args: "Skipped #3: the issue is closed")
    assert bot.main() == 0
    assert "Would change nothing" in capsys.readouterr().out


def test_dry_run_input_must_be_a_boolean() -> None:
    with pytest.raises(ValueError, match="dry-run must be true or false, not 'yes'"):
        bot.Settings.from_env({"INPUT_DRY_RUN": "yes"})
