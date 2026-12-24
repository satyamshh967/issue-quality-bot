import pytest

from issue_quality_bot.checker import Check, CheckResult
from issue_quality_bot.messages import MARKER, build_comment

ALL = tuple(Check)
COMPLETE = CheckResult(present=ALL, missing=())


def result_missing(*missing: Check) -> CheckResult:
    return CheckResult(present=tuple(c for c in ALL if c not in missing), missing=missing)


def test_marker_never_changes() -> None:
    # Comments already posted carry this text. With another marker the bot would post a second one.
    assert MARKER == "<!-- issue-quality-bot -->"


@pytest.mark.parametrize("result", [COMPLETE, result_missing(*ALL)])
def test_comment_starts_with_marker(result: CheckResult) -> None:
    assert build_comment(result).startswith(MARKER + "\n")


@pytest.mark.parametrize("check", ALL)
def test_every_check_has_a_request_with_an_example(check: Check) -> None:
    text = build_comment(result_missing(check))
    assert text.count("\n- ") == 1
    assert "e.g." in text or "```" in text


def test_lists_only_missing_items_in_check_order() -> None:
    text = build_comment(result_missing(Check.STEPS_TO_REPRODUCE, Check.EVIDENCE))
    assert "Steps to reproduce" in text
    assert "Error output or screenshot" in text
    assert "Environment" not in text
    assert "Expected vs actual" not in text
    assert text.index("Steps to reproduce") < text.index("Error output or screenshot")


def test_says_both_an_edit_and_a_reply_trigger_a_recheck() -> None:
    assert "edit the issue or reply" in build_comment(result_missing(Check.ENVIRONMENT))


def test_complete_comment_thanks_and_lists_nothing() -> None:
    text = build_comment(COMPLETE)
    assert "ready for triage" in text
    assert "\n- " not in text


@pytest.mark.parametrize("result", [COMPLETE, result_missing(*ALL)])
def test_tone_is_never_accusatory(result: CheckResult) -> None:
    text = build_comment(result).lower()
    for phrase in ("you forgot", "you didn't", "you failed", "invalid", "you must", "required"):
        assert phrase not in text
