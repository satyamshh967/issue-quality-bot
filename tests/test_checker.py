import time
from pathlib import Path

import pytest

from issue_quality_bot.checker import Check, check_issue

FIXTURES = Path(__file__).parent / "fixtures"
ALL = set(Check)


def missing(body: str | None, title: str = "") -> set[Check]:
    return set(check_issue(title, body).missing)


# --- whole issues -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fixture", "expected_missing"),
    [
        ("good_template.md", set()),
        ("good_issue_form.md", set()),
        ("good_freeform.md", set()),
        ("bad_empty_template.md", ALL),  # untouched default template: placeholders don't count
        ("bad_issue_form_no_response.md", ALL),  # "_No response_" and an empty log block
        ("bad_vague.md", ALL),
        ("non_english.md", {Check.EXPECTED_VS_ACTUAL}),  # lists, versions and code still count
    ],
)
def test_fixtures(fixture: str, expected_missing: set[Check]) -> None:
    body = (FIXTURES / fixture).read_text(encoding="utf-8")
    assert missing(body) == expected_missing


def test_windows_line_endings_give_the_same_result() -> None:
    body = (FIXTURES / "good_issue_form.md").read_text(encoding="utf-8")
    assert missing(body.replace("\n", "\r\n")) == set()


@pytest.mark.parametrize(
    "body",
    [None, "", "   \n\n  ", "<!-- only a template comment -->", "应用在保存时崩溃。"],
)
def test_empty_or_unrecognised_body_misses_everything(body: str | None) -> None:
    assert missing(body) == ALL


def test_title_is_checked_too() -> None:
    assert Check.EVIDENCE not in missing("", title="TypeError: x is undefined when saving")


def test_replies_from_the_reporter_count_like_the_body() -> None:
    replies = ["Sorry! I'm on v2.4.1, Windows 11.", "```\nTypeError: x is undefined\n```"]
    result = check_issue("Crash", "1. Open settings\n2. Click Save\n\nExpected it saves, but it crashes.", replies)
    assert result.passed


def test_quoted_lines_in_a_reply_do_not_count() -> None:
    # Replying with a quote of the bot's own examples must not satisfy the checks.
    quote = '> **Environment**: e.g. "v2.4.1, Windows 11, Chrome 120"\n> Paste text inside a code block'
    assert Check.ENVIRONMENT in check_issue("", "It crashes.", [quote]).missing
    assert Check.ENVIRONMENT not in check_issue("", "It crashes.", [quote + "\n\nLinux, v3.0.1"]).missing


def test_an_unclosed_code_block_in_one_reply_does_not_make_the_next_one_a_log() -> None:
    assert set(check_issue("", "", ["```", "thanks!"]).missing) == ALL


@pytest.mark.parametrize("body", ["It broke <!-- unclosed hint", "It broke\n```\nunclosed code block"])
def test_an_unclosed_block_in_the_body_does_not_hide_a_reply(body: str) -> None:
    reply = "1. Open settings\n2. Click Save\n\n### Expected\nIt saves\n\n### Actual\nIt closes\n\n### OS\nWindows 11"
    assert set(check_issue("", body, [reply]).missing) <= {Check.EVIDENCE}


def test_later_chat_about_an_error_does_not_reopen_a_complete_report() -> None:
    body = "1. Open settings\n2. Click Save\n\nExpected: it saves. Actual: nothing happens. v2.4.1"
    assert check_issue("Save does nothing", body).passed
    assert check_issue("Save does nothing", body, ["My colleague got an error too"]).passed


def test_result_lists_present_and_missing_in_check_order() -> None:
    result = check_issue("", "Expected: it saves\nActual: it crashes")
    assert result.present == (Check.EXPECTED_VS_ACTUAL,)
    assert result.missing == (Check.STEPS_TO_REPRODUCE, Check.ENVIRONMENT, Check.EVIDENCE)
    assert not result.passed


def test_complete_issue_passes() -> None:
    assert check_issue("", (FIXTURES / "good_freeform.md").read_text(encoding="utf-8")).passed


# --- steps to reproduce -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "## Steps to Reproduce\nOpen the app and click save.",
        "### How to reproduce\nRun `make test`.",
        "**Repro steps**\nClick the button twice.",
        "Steps to reproduce:\nlog in, then open settings",
        "1. Open the app\n2. Click save",
        "1) Open the app\n\n2) Click save",
        "To reproduce, start the server and open /health.",
        "```python\nimport subprocess\nsubprocess.run(['ls'], timeout=float('inf'))\n```",
        "<details><summary>Reproducer</summary>\n\nsee the attached zip\n</details>",
        "### What did you do?\nRan `go test ./...` on NetBSD.",
        "### Testcase Gist URL\nhttps://gist.github.com/5042e7e0b320461ca0bb86908239bd5b",
    ],
)
def test_steps_found(body: str) -> None:
    assert Check.STEPS_TO_REPRODUCE not in missing(body)


@pytest.mark.parametrize(
    "body",
    [
        "## Steps to reproduce\n",
        "## Steps to reproduce\n<!-- Please list the steps -->\n## Expected\nIt works.",
        "1. Only one step",
        "It crashes sometimes.",
        "```shell\n$ npm start\nError: boom\n```",  # log-style block, not a reproducer
        "```\nplain output\n```",
        "### Testcase Gist URL\n_No response_",
    ],
)
def test_steps_missing(body: str) -> None:
    assert Check.STEPS_TO_REPRODUCE in missing(body)


# --- expected vs actual -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "Expected: the file saves\nActual: the app crashes",
        "### Expected behavior\nSaves.\n### Actual behavior\nCrashes.",
        "## Expected vs actual\nSaves fine / crashes.",
        "It should save the file, but it crashes instead.",
        "I expected a 200 response but got a 500.",
        "Running `deno check` results in a type error. It should pass.",
        # A lead-in sentence ending in ":" must not empty the section it sits in.
        "## Expected Behaviour\nin Node.js the above code prints:\n```\nENODATA\n```\n"
        "## Actual Behaviour\nin Deno it prints:\n```\nENOTFOUND\n```",
        "### Actual behavior\nThe console output:\n```\nboom\n```\n### Expected behavior\nNo error.",
        "Output:\n```\nLegend: ...\n```\nExpected output:\n```\n(no legend)\n```",
        "I should get a status of 200.\n\nI get a status code of 407.",
        # Go-style and Node-style issue templates
        "### What did you see happen?\nA panic.\n### What did you expect to see?\nNo panic.",
        "### What is the expected behavior?\nIt resolves.\n### What do you see instead?\nIt hangs.",
        "## What went wrong\nThe mesh is black.\n## What I expected\nA lit mesh.",  # Bevy
        "It used to work in v1.2, but now I get a blank page.",  # regression: before = expected
        "This works...\n```js\nf(1)\n```\n...but this fails:\n```js\nf(2)\n```",
        "Regression since 2.0: the button shows the wrong label instead of Save.",
    ],
)
def test_expected_vs_actual_found(body: str) -> None:
    assert Check.EXPECTED_VS_ACTUAL not in missing(body)


@pytest.mark.parametrize(
    "body",
    [
        "### Expected behavior\nSaves.",  # only half of it
        "It crashes when I click save.",
        "### Expected behavior\n\n### Actual behavior\n_No response_",
        "I worked around it by restarting, but it shows a blank page.",  # no expectation stated
        "## What went wrong\nThe mesh is black.",
    ],
)
def test_expected_vs_actual_missing(body: str) -> None:
    assert Check.EXPECTED_VS_ACTUAL in missing(body)


# --- environment ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "OS: Windows 11",
        "- **Browser**: Firefox",
        "Tested in Chrome 120.",
        "Happens with version 2.3.1 of the app.",
        "Running v1.4.0",
        "## Environment\nmy work laptop, latest build",
    ],
)
def test_environment_found(body: str) -> None:
    assert Check.ENVIRONMENT not in missing(body)


@pytest.mark.parametrize(
    "body",
    [
        "It breaks on my machine.",
        "Happens in an edge case with empty lists.",  # "edge" alone is not the browser
        "## Environment\n<!-- OS, version, browser -->",
        "- OS: [e.g. iOS]",
        "### Installed Versions\n<details>\n\nReplace this line with the output of "
        "pd.show_versions()\n\n</details>",
    ],
)
def test_environment_missing(body: str) -> None:
    assert Check.ENVIRONMENT in missing(body)


# --- evidence ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "```\nsome output\n```",
        "~~~\nlog line\n~~~",
        "![screenshot](https://example.com/a.png)",
        '<img width="500" src="https://example.com/x">',
        "https://github.com/user-attachments/assets/abc123",
        "See https://i.imgur.com/abc.png",
        "TypeError: x is undefined",
        "Traceback (most recent call last):",
        "    at render (app.js:10:5)",
        "The process exited with code 137.",
        "ERROR [main] connection lost",
        "fs.rmSync fails with: EPERM, Permission denied",
        "the shell splits the path and `node` exits 1",
    ],
)
def test_evidence_found(body: str) -> None:
    assert Check.EVIDENCE not in missing(body)


@pytest.mark.parametrize(
    "body",
    [
        "```\n\n```\nThanks!",  # empty code block
        "I run `npm start` and it errors.",  # inline code is a command, not evidence
        "I get an error.",
        "EVERY time I press EXIT it closes.",  # capitals that aren't error codes
        "## Screenshots\nIf applicable, add screenshots to help explain your problem.",
        "## Screenshots\nN/A",
        "### Logs\nnone",
    ],
)
def test_evidence_missing(body: str) -> None:
    assert Check.EVIDENCE in missing(body)


@pytest.mark.parametrize(
    "body",
    [
        "Running it prints:\n\n    {\"status\": 500, \"detail\": null}\n\nThen it stops.",
        "The config:\n\n\tcommand = node $DIR/app.js",
    ],
)
def test_indented_code_block_is_evidence(body: str) -> None:
    assert Check.EVIDENCE not in missing(body)


@pytest.mark.parametrize(
    "body",
    ["1. Open the app\n\n    Then wait a minute.", "- one item\n\n    more about that item"],
)
def test_indented_list_continuation_is_not_evidence(body: str) -> None:
    assert Check.EVIDENCE in missing(body)


UI_BUG = "1. Open two tabs\n2. Right-click the inactive tab\n\nExpected: it is duplicated.\nActual: the active tab is duplicated instead."


@pytest.mark.parametrize(
    ("body", "title"),
    [
        (UI_BUG, ""),
        (UI_BUG + "\nNo error is shown and it doesn't crash.", ""),  # negated: still no output to ask for
        (UI_BUG, "UI bug, no error output"),  # seen live: this title once made the bot ask for output
    ],
)
def test_behavior_bug_with_steps_and_expected_vs_actual_needs_no_error_output(body: str, title: str) -> None:
    assert Check.EVIDENCE not in missing(body, title=title)


@pytest.mark.parametrize(
    ("body", "title"),
    [
        (UI_BUG.replace("instead.", "instead, then the app crashes."), ""),  # crash: output needed
        (UI_BUG, "Error when duplicating a tab"),  # the title counts too
        ("1. Open two tabs\n2. Right-click the inactive tab", ""),  # no expected vs actual
    ],
)
def test_evidence_still_needed_for_errors_or_incomplete_reports(body: str, title: str) -> None:
    assert Check.EVIDENCE in missing(body, title=title)


# --- markdown structure -----------------------------------------------------------------------


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_lines_inside_code_blocks_are_not_headings(fence: str) -> None:
    # If "# my laptop config" were read as a heading, the Environment section would look empty.
    assert Check.ENVIRONMENT not in missing(f"### Environment\n{fence}\n# my laptop config\nram=16gb\n{fence}")
    assert Check.ENVIRONMENT in missing(f"{fence}\n### Environment\nfoo\n{fence}")
    assert Check.ENVIRONMENT in missing(f"{fence}\nplatform: foo\n{fence}")
    assert Check.ENVIRONMENT not in missing(f"{fence}\nfoo\n{fence}\n### Environment\nfoo")  # after it closes


@pytest.mark.parametrize("line", ["Device: Pixel 8", "- **Platform:** Steam Deck", "* __Runtime__: custom build"])
def test_a_label_with_its_value_on_one_line_counts(line: str) -> None:
    assert Check.ENVIRONMENT not in missing(line)


def test_a_label_with_a_placeholder_on_one_line_does_not_count() -> None:
    assert missing("- OS: N/A\n**Steps to reproduce:** n/a\nExpected: tbd\nActual: -\n__Logs__: _No response_") == ALL
    assert Check.EXPECTED_VS_ACTUAL not in missing("Expected: a popup\nActual: nothing")


# Every heading and word the rules name, alone, so none can be dropped or shadowed unnoticed.
@pytest.mark.parametrize(
    ("check", "headings"),
    [
        (Check.STEPS_TO_REPRODUCE, "Reproduction|Repro|Steps|What did you do?|Test case|Testcase|Gist|Fiddle|Playground"),
        (Check.EXPECTED_VS_ACTUAL, "Actual|Current behavior|What happens|What went wrong|What is shown instead"
         "|What did you see?|What I saw|Observed|Describe the bug|Description|Problem|Output|Result"),
        (Check.ENVIRONMENT, "Environment|Env|System info|Version|Platform|OS|Operating system|Browser|Device|Runtime"
         "|Desktop|Smartphone"),
        (Check.EVIDENCE, "Log|Logs|Error|Exception|Stack|Trace|Screenshots|Evidence|Output|Crash|Console|Image|Video"
         "|Recording"),
    ],
)
def test_every_heading_counts(check: Check, headings: str) -> None:
    other_half = "### Expected\nfoo\n" if check == Check.EXPECTED_VS_ACTUAL else ""
    assert [h for h in headings.split("|") if check in missing(f"{other_half}### {h}\nfoo")] == []


def test_every_environment_name_counts() -> None:
    names = (
        "Windows|macOS|mac os|OS X|OSX|Linux|Ubuntu|Debian|Fedora|CentOS|Android|iOS|iPadOS|Chrome|Chromium|Firefox"
        "|Safari|Microsoft Edge|MS Edge|Opera|Brave|Node|Node.js|nodejs|Python|Java|JDK|dotnet|.NET|Ruby|PHP|Deno|Bun"
        "|golang|rustc|Kotlin|Swift|version 3|version: v3|v2.4|2.4.1"
    )
    assert [n for n in names.split("|") if Check.ENVIRONMENT in missing(f"I use {n} here.")] == []


@pytest.mark.parametrize(
    ("check", "phrases"),
    [
        (Check.STEPS_TO_REPRODUCE, "step to repro|steps to reproduce|how to reproduce|to reproduce|repro steps"
         "|reproduction steps|reproducer|reproducible example|minimal example|minimal reproducible example"),
        (Check.EXPECTED_VS_ACTUAL, "expect|expects|expected|expecting|expectation|should|supposed to|regression"
         "|regressed|regresses|used to work|used to be|worked fine|worked correctly|worked before|worked in|worked on"
         "|worked with|this works|works fine in|works correctly on|works as expected with|is not affected"
         "|are not affected|was not affected"),
        (Check.EVIDENCE, "https://x.io/a.png|https://x.io/a.jpg|https://x.io/a.jpeg|https://x.io/a.gif"
         "|https://x.io/a.webp|https://github.com/user-attachments/assets/1|![](a)|<img src=a>|TypeError: a"
         "|IOException: a|Traceback (most recent call last)|panic: a|ERROR|FATAL|exit 1|exits with code 1"
         "|exited with status 1|segmentation fault|EPERM|ENOENT|EACCES|EEXIST|ECONNREFUSED|ECONNRESET|EADDRINUSE"
         "|ETIMEDOUT"),
    ],
)
def test_every_phrase_counts(check: Check, phrases: str) -> None:
    other_half = "I got foo.\n" if check == Check.EXPECTED_VS_ACTUAL else ""
    assert [p for p in phrases.split("|") if check in missing(f"{other_half}So {p} foo")] == []


def test_every_way_to_say_what_happened_counts() -> None:
    phrases = (
        "actual|instead|got|observed|what happens|what happened|current behavior|current behaviour|result in"
        "|results in|I get|I see|I saw|I'm getting|im seeing"
    ).split("|")
    verbs = (
        "get|gets|see|saw|show|shows|showed|return|returns|returned|throw|throws|threw|crash|crashes|crashed|fail"
        "|fails|failed|hang|hangs|freeze|freezes|error|errors"
    ).split("|")
    phrases += [f"but they {verb}" for verb in verbs]
    assert [p for p in phrases if Check.EXPECTED_VS_ACTUAL in missing(f"I expected foo.\nSo {p} foo")] == []


def test_every_error_word_asks_for_the_output() -> None:
    words = (
        "crash|crashes|error|errors|exception|exceptions|panic|panics|traceback|stack trace|stacktrace|segfault"
        "|segfaults|segmentation fault|fatal|abort|aborts|aborted|core dump|core dumped"
    )
    body = "1. Open it\n2. Save it\n\nExpected: foo\nActual: bar"
    assert Check.EVIDENCE not in missing(body)
    # "segmentation fault" is itself proof, so it only has to not count as missing.
    asked = [w for w in words.split("|") if Check.EVIDENCE in missing(f"{body}, then {w} foo")]
    assert asked == [w for w in words.split("|") if w != "segmentation fault"]


def test_log_style_code_blocks_are_not_steps_but_code_is() -> None:
    logs = "text|txt|log|logs|console|output|plaintext|shell|sh|bash|zsh|powershell|pwsh|cmd|bat|diff"
    assert [x for x in logs.split("|") if Check.STEPS_TO_REPRODUCE not in missing(f"```{x}\nfoo\n```")] == []
    assert Check.STEPS_TO_REPRODUCE not in missing("```js\nfoo\n```")


@pytest.mark.parametrize("unit", ["a", "![a](", "![a", "`", "~~~", "http://", "<details"])
def test_max_size_adversarial_body_is_fast(unit: str) -> None:
    # Regression: these 64 KB bodies (GitHub's limit) once took 3-11 s through regex backtracking.
    start = time.perf_counter()
    missing(unit * (65_536 // len(unit)))
    assert time.perf_counter() - start < 2
