"""Build the text of the bot's single comment. Pure functions, no network."""

from issue_quality_bot.checker import Check, CheckResult

# Hidden in rendered markdown; lets the bot find and edit its own comment instead of posting again.
MARKER = "<!-- issue-quality-bot -->"

_ASKS: dict[Check, str] = {
    Check.STEPS_TO_REPRODUCE: (
        "**Steps to reproduce**: the exact steps that trigger the bug, "
        'e.g. "1. Open Settings 2. Click Save 3. See the error"'
    ),
    Check.EXPECTED_VS_ACTUAL: (
        "**Expected vs actual behavior**: what you expected and what happened instead, "
        'e.g. "Expected: the settings are saved. Actual: nothing happens."'
    ),
    Check.ENVIRONMENT: (
        "**Environment**: the version you're using, your OS, and your browser or runtime, "
        'e.g. "v2.4.1, Windows 11, Chrome 120"'
    ),
    Check.EVIDENCE: (
        "**Error output or screenshot**: an error message, log snippet, stack trace or screenshot. "
        "Paste text inside a code block (between two ``` lines)"
    ),
}


def build_comment(result: CheckResult) -> str:
    """Return the bot's comment for `result`, starting with `MARKER`.

    Lists what's missing with a short example of each, or thanks the reporter when complete.
    """
    if result.passed:
        return (
            f"{MARKER}\n"
            "Thanks for adding the details! This report has everything maintainers need "
            "and is ready for triage. ✅"
        )
    asks = "\n".join(f"- {_ASKS[check]}" for check in result.missing)
    return (
        f"{MARKER}\n"
        "Thanks for reporting this! To help maintainers reproduce and fix it faster, "
        "could you add the following? Edit the issue or reply below, either works:\n\n"
        f"{asks}\n\n"
        "This comment updates automatically when you edit the issue or reply."
    )
