from collections.abc import Iterator

import pytest
import requests
import responses
from responses import matchers

from issue_quality_bot.github_client import DryRunClient, GitHubClient
from issue_quality_bot.messages import MARKER

REPO = "https://api.github.com/repos/octo/app"
BOT = {"login": "github-actions[bot]", "type": "Bot"}
HUMAN = {"login": "someone", "type": "User"}


@pytest.fixture
def api() -> Iterator[responses.RequestsMock]:
    # Fails the test if a registered call is never made, or an unregistered one is.
    with responses.RequestsMock() as mock:
        yield mock


@pytest.fixture
def client() -> GitHubClient:
    return GitHubClient(token="t0ken", repo="octo/app")


# --- finding the bot's comment ----------------------------------------------------------------


def test_sends_auth_and_api_version_headers(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.get(
        f"{REPO}/issues/1/comments",
        json=[],
        match=[
            matchers.header_matcher(
                {"Authorization": "Bearer t0ken", "X-GitHub-Api-Version": "2022-11-28"}
            )
        ],
    )
    client.find_bot_comment(1)


def test_finds_the_bot_comment_by_marker(api: responses.RequestsMock, client: GitHubClient) -> None:
    ours = {"id": 7, "body": f"{MARKER}\nhello", "user": BOT}
    api.get(
        f"{REPO}/issues/1/comments",
        json=[{"id": 5, "body": "first!", "user": HUMAN}, ours],
    )
    assert client.find_bot_comment(1) == ours


def test_never_picks_a_human_comment_that_quotes_the_marker(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    api.get(f"{REPO}/issues/1/comments", json=[{"id": 5, "body": MARKER, "user": HUMAN}])
    assert client.find_bot_comment(1) is None


def test_ignores_other_bots_and_deleted_users(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.get(
        f"{REPO}/issues/1/comments",
        json=[
            {"id": 5, "body": "Thanks! (another bot)", "user": BOT},
            {"id": 6, "body": MARKER, "user": None},
            {"id": 8, "body": None, "user": BOT},
        ],
    )
    assert client.find_bot_comment(1) is None


def test_never_picks_another_apps_comment_that_quotes_the_marker(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    other_app = {"login": "triage-helper[bot]", "type": "Bot"}
    api.get(f"{REPO}/issues/1/comments", json=[{"id": 5, "body": f"Quoting: {MARKER}", "user": other_app}])
    assert client.find_bot_comment(1) is None


def test_recognizes_github_actions_by_app_when_the_login_differs(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    # In case GitHub Enterprise Server names the Actions bot differently.
    comment = {
        "id": 5, "body": MARKER, "user": {"login": "actions[bot]", "type": "Bot"},
        "performed_via_github_app": {"slug": "github-actions"},
    }
    api.get(f"{REPO}/issues/1/comments", json=[comment])
    assert client.find_bot_comment(1) == comment


def test_follows_pagination(api: responses.RequestsMock, client: GitHubClient) -> None:
    page2 = f"{REPO}/issues/1/comments?per_page=100&page=2"
    api.get(
        f"{REPO}/issues/1/comments",
        match=[matchers.query_param_matcher({"per_page": "100"})],
        json=[{"id": i, "body": "chatter", "user": HUMAN} for i in range(100)],
        headers={"Link": f'<{page2}>; rel="next"'},
    )
    api.get(
        f"{REPO}/issues/1/comments",
        match=[matchers.query_param_matcher({"per_page": "100", "page": "2"})],
        json=[{"id": 200, "body": MARKER, "user": BOT}],
    )
    assert client.find_bot_comment(1)["id"] == 200


# --- comments ---------------------------------------------------------------------------------


def test_comment_bodies_by_returns_only_that_users_comments(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    api.get(
        f"{REPO}/issues/1/comments",
        json=[
            {"id": 1, "body": "v1.2.3 on Linux", "user": HUMAN},
            {"id": 2, "body": "me too", "user": {"login": "other", "type": "User"}},
            {"id": 3, "body": MARKER, "user": BOT},
            {"id": 4, "body": None, "user": HUMAN},
            {"id": 5, "body": "ghost", "user": None},
        ],
    )
    assert client.comment_bodies_by(1, "someone") == ["v1.2.3 on Linux", ""]


def test_create_comment(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.post(
        f"{REPO}/issues/3/comments",
        match=[matchers.json_params_matcher({"body": "hi"})],
        status=201,
        json={},
    )
    client.create_comment(3, "hi")


def test_update_comment(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.patch(
        f"{REPO}/issues/comments/7",
        match=[matchers.json_params_matcher({"body": "new"})],
        json={},
    )
    client.update_comment(7, "new")


def test_delete_comment_tolerates_one_already_gone(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.delete(f"{REPO}/issues/comments/7", status=204)
    api.delete(f"{REPO}/issues/comments/8", status=404)
    client.delete_comment(7)
    client.delete_comment(8)


def test_retries_a_brief_outage_on_reads(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.get(f"{REPO}/issues/1/comments", status=503)
    api.get(f"{REPO}/issues/1/comments", json=[])
    assert client.find_bot_comment(1) is None
    assert len(api.calls) == 2


def test_retries_a_brief_outage_when_updating_a_comment(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.patch(f"{REPO}/issues/comments/7", status=502, headers={"Retry-After": "0"})
    api.patch(f"{REPO}/issues/comments/7", json={})
    client.update_comment(7, "new")


def test_never_retries_posting_a_comment(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.post(f"{REPO}/issues/1/comments", status=502)
    with pytest.raises(requests.HTTPError):
        client.create_comment(1, "hi")
    assert len(api.calls) == 1  # a retry could post the comment twice


def test_errors_are_raised_for_the_caller_to_log(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    api.post(f"{REPO}/issues/3/comments", status=403, json={"message": "Resource not accessible"})
    with pytest.raises(requests.HTTPError, match="403"):
        client.create_comment(3, "hi")


# --- labels -----------------------------------------------------------------------------------


def test_ensure_label_creates_it(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.post(
        f"{REPO}/labels",
        match=[
            matchers.json_params_matcher(
                {"name": "needs-info", "color": "d93f0b", "description": "More details needed"}
            )
        ],
        status=201,
        json={},
    )
    client.ensure_label("needs-info", "d93f0b", "More details needed")


def test_ensure_label_accepts_already_existing(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    api.post(
        f"{REPO}/labels",
        status=422,
        json={"message": "Validation Failed", "errors": [{"code": "already_exists"}]},
    )
    client.ensure_label("needs-info", "d93f0b", "More details needed")


def test_ensure_label_raises_on_other_validation_errors(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    api.post(f"{REPO}/labels", status=422, json={"errors": [{"code": "invalid", "field": "color"}]})
    with pytest.raises(requests.HTTPError):
        client.ensure_label("needs-info", "not-a-color", "")


def test_get_labels_returns_current_names(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.get(
        f"{REPO}/issues/3/labels",
        match=[matchers.query_param_matcher({"per_page": "100"})],
        json=[{"name": "bug"}, {"name": "Needs-Info"}],
    )
    assert client.get_labels(3) == ["bug", "Needs-Info"]


def labeled(name: str, actor: dict[str, str]) -> dict[str, object]:
    return {"event": "labeled", "label": {"name": name}, "actor": actor}


def unlabeled(name: str, actor: dict[str, str]) -> dict[str, object]:
    return {**labeled(name, actor), "event": "unlabeled"}


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([labeled("needs-info", BOT)], True),
        ([labeled("needs-info", HUMAN)], False),
        ([labeled("needs-info", BOT), {"event": "unlabeled"}, labeled("Needs-Info", HUMAN)], False),
        ([labeled("needs-info", HUMAN), labeled("bug", BOT), labeled("NEEDS-INFO", BOT)], True),
        ([labeled("bug", BOT)], False),  # never added: treat it as a person's, leave it alone
    ],
)
def test_labeled_by_bot_looks_at_who_added_it_last(
    api: responses.RequestsMock, client: GitHubClient, events: list[object], expected: bool
) -> None:
    api.get(f"{REPO}/issues/3/events", json=events)
    assert client.labeled_by_bot(3, "needs-info") is expected


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([], False),  # never had it
        ([labeled("needs-info", BOT)], False),
        ([labeled("needs-info", BOT), unlabeled("Needs-Info", HUMAN)], True),
        ([labeled("needs-info", BOT), unlabeled("needs-info", BOT)], False),
        ([labeled("needs-info", BOT), unlabeled("needs-info", HUMAN), labeled("needs-info", HUMAN)], False),
        ([labeled("needs-info", BOT), unlabeled("bug", HUMAN)], False),
    ],
)
def test_unlabeled_by_person_looks_at_the_last_change(
    api: responses.RequestsMock, client: GitHubClient, events: list[object], expected: bool
) -> None:
    api.get(f"{REPO}/issues/3/events", json=events)
    assert client.unlabeled_by_person(3, "needs-info") is expected


def test_add_labels(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.post(
        f"{REPO}/issues/3/labels",
        match=[matchers.json_params_matcher({"labels": ["needs-info"]})],
        json=[],
    )
    client.add_labels(3, ["needs-info"])


def test_remove_label_url_encodes_the_name(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.delete(f"{REPO}/issues/3/labels/needs%20info%2Fmore", json=[])
    client.remove_label(3, "needs info/more")


def test_remove_label_ignores_a_label_the_issue_does_not_have(
    api: responses.RequestsMock, client: GitHubClient
) -> None:
    api.delete(f"{REPO}/issues/3/labels/needs-info", status=404, json={"message": "Label does not exist"})
    client.remove_label(3, "needs-info")


def test_remove_label_raises_on_server_error(api: responses.RequestsMock, client: GitHubClient) -> None:
    api.delete(f"{REPO}/issues/3/labels/needs-info", status=500)
    with pytest.raises(requests.HTTPError):
        client.remove_label(3, "needs-info")


# --- GitHub Enterprise Server -----------------------------------------------------------------


def test_custom_api_url(api: responses.RequestsMock) -> None:
    api.post("https://ghe.example.com/api/v3/repos/octo/app/issues/1/labels", json=[])
    GitHubClient("t", "octo/app", api_url="https://ghe.example.com/api/v3/").add_labels(1, ["x"])


# --- dry run ----------------------------------------------------------------------------------


def test_dry_run_client_reads_but_never_writes(api: responses.RequestsMock) -> None:
    client = DryRunClient(token="t0ken", repo="octo/app")
    api.get(f"{REPO}/issues/1/labels", json=[{"name": "bug"}])  # reads still go to the API
    assert client.get_labels(1) == ["bug"]

    # No write is registered with the mock, so any real request would fail the test.
    client.create_comment(1, "hello")
    client.update_comment(7, "new")
    client.delete_comment(7)
    client.ensure_label("needs-info", "d93f0b", "x")
    client.add_labels(1, ["needs-info"])
    client.remove_label(1, "ready-for-triage")
    assert client.would == [
        "post this comment on #1:\n\nhello",
        "change its comment 7 to:\n\nnew",
        "delete its comment 7",
        "add the label needs-info",
        "remove the label ready-for-triage",
    ]
