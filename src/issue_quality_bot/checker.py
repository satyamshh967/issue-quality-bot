"""Decide whether a bug report contains what maintainers need. Pure functions, no network.

Each piece of information is found in one of two ways:

1. A section heading that names it ("### Steps to reproduce", "**Expected behavior**",
   "Environment:", or an inline "OS: Windows 11") with real content under it.
2. A clear signal anywhere in the text: a numbered list, "expected ... but got", an OS name,
   a stack trace, a screenshot link, and so on.

Template filler (HTML comments, "_No response_", GitHub's default-template placeholders, empty
code blocks) is removed first, so an untouched template never passes.

Evidence is not needed for a behaviour bug that has steps and expected vs actual and mentions no
error or crash: for those, the description is the evidence.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class Check(StrEnum):
    """The four things every bug report should contain, in the order they're reported."""

    STEPS_TO_REPRODUCE = "steps_to_reproduce"
    EXPECTED_VS_ACTUAL = "expected_vs_actual"
    ENVIRONMENT = "environment"
    EVIDENCE = "evidence"


@dataclass(frozen=True)
class CheckResult:
    """What a bug report contains and what it lacks, each in `Check` order."""

    present: tuple[Check, ...]
    missing: tuple[Check, ...]

    @property
    def passed(self) -> bool:
        """True when nothing is missing."""
        return not self.missing


# --- cleaning ---------------------------------------------------------------------------------

# HTML comments (template hints) and <details>/<summary> wrappers (their text is kept).
_HTML_NOISE = re.compile(r"<!--.*?(?:-->|\Z)|</?(?:details|summary)\b[^>]{0,500}>", re.S | re.I)
# Lines from GitHub's default bug template and issue forms that mean "not filled in".
_PLACEHOLDER = re.compile(
    r"^.*(?:\[e\.?g\.?[,\s]|'\.{3,}'|a clear and concise description"
    r"|if applicable, add screenshots|add any other context about the problem"
    r"|steps to reproduce the behaviou?r|replace this line).*$"
    r"|^[ \t]*\d+[.)][ \t]*see error\.?[ \t]*$"
    r"|^[ \t]*(?:_no response_|n/?a|none|nothing|idk|tbd|todo|-+)[ \t]*\.?[ \t]*$"
    # The same on one line, "- **OS:** N/A". Not "Actual: nothing", which can be the answer.
    r"|^[ \t]*(?:[-*+][ \t]+)?(?:\*\*|__)?[A-Za-z][\w /&'.-]{0,40}?(?:\*\*|__)?[ \t]*:(?:\*\*|__)?[ \t]*"
    r"(?:_no response_|n/?a|idk|tbd|todo|-+)[ \t]*\.?[ \t]*$",
    re.I | re.M,
)
_EMPTY_FENCE = re.compile(r"^ {0,3}(`{3,}+|~{3,}+)[^\n]*\n(?:[ \t]*\n)*? {0,3}\1[ \t]*$", re.M)


def _clean(body: str) -> str:
    text = _HTML_NOISE.sub("", body.replace("\r\n", "\n"))
    return _EMPTY_FENCE.sub("", _PLACEHOLDER.sub("", text))


# --- markdown sections ------------------------------------------------------------------------

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ATX_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)[ \t#]*$")
_BOLD_HEADING = re.compile(r"^[ \t]*(\*\*|__)(.+?)\1[ \t]*:?[ \t]*$")
# "Label: value", optionally bulleted or bold: "- **OS:** Windows" or "Steps to reproduce:".
_LABEL = re.compile(
    r"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*|__)?([A-Za-z][\w /&'.-]{0,40}?)(?:\*\*|__)?[ \t]*:(?:\*\*|__)?[ \t]*(.*)$"
)


def _heading(line: str) -> str | None:
    if m := _ATX_HEADING.match(line):
        return m[1]
    if m := _BOLD_HEADING.match(line):
        return m[2]
    return None


def _is_known_heading(text: str) -> bool:
    return any(heading.search(text) for parts in _RULES.values() for heading, _ in parts)


def _parse(text: str) -> tuple[list[tuple[str, str]], str]:
    """Split markdown into (heading, content) pairs, plus all text that isn't a heading.

    `#` lines and bold-only lines are headings. A "Label:" line is a heading only if the label
    is one we look for ("Steps to reproduce:"), so lead-ins like "the code prints:" stay text.
    An inline "Label: value" line stays in the text and also becomes its own tiny section, so
    "OS: Windows 11" counts like a heading. Lines inside code blocks are never headings.
    """
    sections: list[tuple[str, list[str]]] = [("", [])]
    inline: list[tuple[str, str]] = []
    free: list[str] = []
    fence = ""
    for line in text.split("\n"):
        if fence:
            if line.strip().startswith(fence):
                fence = ""
        elif m := _FENCE.match(line):
            fence = m[1]
        elif (heading := _heading(line)) is not None:
            sections.append((heading, []))
            continue
        elif (m := _LABEL.match(line)) and not m[2]:
            if _is_known_heading(m[1]):
                # Also kept in the section above, so "The console output:" under "### Actual"
                # doesn't leave that section looking empty.
                sections[-1][1].append(line)
                sections.append((m[1], []))
                continue
        elif m:
            inline.append((m[1], m[2]))
        sections[-1][1].append(line)
        free.append(line)

    pairs = [(heading, "\n".join(lines)) for heading, lines in sections] + inline
    return pairs, "\n".join(free)


# --- rules ------------------------------------------------------------------------------------


def _ci(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I | re.M)


_STEPS = _ci(
    r"^[ \t]*\d+[.)][ \t]+\S.*\n(?:[ \t]*\n)*[ \t]*\d+[.)][ \t]+\S"  # numbered list, 2+ items
    r"|\b(?:steps? to repro(?:duce)?|how to reproduce|to reproduce|repro(?:duction)? steps"
    r"|reproducer|reproducible example|minimal (?:reproducible )?example)\b"
    # A code snippet in a programming language is a reproducer; log-style blocks are not.
    r"|^ {0,3}(?:`{3,}|~{3,})[ \t]*(?!(?:text|txt|log|logs|console|output|plaintext"
    r"|shell|sh|bash|zsh|powershell|pwsh|cmd|bat|diff)\b)[a-z]"
)
_EXPECTED = _ci(
    r"\bexpect(?:s|ed|ing|ation)?\b|\bshould\b|\bsupposed to\b"
    # What it did before, or does elsewhere, is the expected behaviour of a regression.
    r"|\bregress(?:ion|ed|es)?\b|\bused to (?:work|be)\b|\bworked (?:fine|correctly|before|in|on|with)\b"
    r"|\bthis works\b|\bworks (?:fine|correctly|as expected) (?:in|on|with)\b|\b(?:is|are|was) not affected\b"
)
_ACTUAL = _ci(
    r"\bactual\b|\binstead\b|\bgot\b|\bobserved\b|\bwhat happen(?:s|ed)\b|\bcurrent behaviou?r\b"
    r"|\bresults? in\b|\bi (?:get|see|saw)\b|\bi'?m (?:getting|seeing)\b"
    r"|\bbut\b[^\n]{0,60}?\b(?:get|gets|see|saw|shows?|showed|returns?|returned|throws?|threw"
    r"|crash(?:es|ed)?|fails?|failed|hangs?|freezes?|errors?)\b"
)
_ENVIRONMENT = _ci(
    r"\b(?:windows|macos|mac ?os|os ?x|linux|ubuntu|debian|fedora|centos|android|ios|ipados"
    r"|chrome|chromium|firefox|safari|(?:microsoft|ms) edge|opera|brave"
    r"|node(?:\.?js)?|python|java|jdk|dotnet|ruby|php|deno|bun|golang|rustc|kotlin|swift)\b"
    r"|(?<!\w)\.net\b|\bversion\s*:?\s*v?\d|\bv\d+(?:\.\d+)+\b|\b\d+\.\d+\.\d+\b"
)
# Words that mean error output exists, so a behaviour description alone isn't evidence enough.
# Negated mentions ("no error is shown", "doesn't crash") don't count.
_ERRORISH = _ci(
    r"(?<!\bno )(?<!\bany )(?<!\bwithout )(?<!\bnot )(?<!\bnever )(?<!n't )(?<!\bzero )"
    r"\b(?:crash\w*|errors?|exceptions?|panic\w*|traceback|stack ?trace|segfault\w*|segmentation fault"
    r"|fatal|abort(?:s|ed)?|core dump\w*)\b"
)
_EVIDENCE = _ci(
    r"^ {0,3}(?:`{3,}+|~{3,}+)[^\n]*\n\s*\S"  # code block with content (empty ones were removed)
    # Indented code block: after a blank line that follows plain text, not a list item (whose
    # indented lines just continue the item).
    r"|^(?![ \t]*(?:[-*+]|\d+[.)])[ \t])[^ \t\n][^\n]*\n(?:[ \t]*+\n)+(?: {4}|\t)[ \t]*+\S"
    r"|!\[[^\]\n]{0,500}\]\(|<img\b|https?://\S{1,500}?\.(?:png|jpe?g|gif|webp)\b"  # images
    r"|https?://github\.com/user-attachments/"  # drag-and-drop uploads
    r"|\b\w*(?:error|exception):|Traceback \(most recent call last\)|\bpanic:"
    r"|^[ \t]+at [\w.$<>]+ ?\(.*:\d+"  # JS / Java stack frame
    r"|(?-i:\b(?:ERROR|FATAL)\b)|\bexit(?:s|ed)?(?: with)?(?: code| status)? \d+\b|\bsegmentation fault\b"
    r"|(?-i:\bE(?:PERM|NOENT|ACCES|EXIST|CONNREFUSED|CONNRESET|ADDRINUSE|TIMEDOUT)\b)"  # OS error codes
)

# Each check needs every one of its parts; a part is (heading pattern, free-text pattern).
_RULES: dict[Check, tuple[tuple[re.Pattern[str], re.Pattern[str]], ...]] = {
    Check.STEPS_TO_REPRODUCE: (
        (_ci(r"reproduc|\brepro\b|\bsteps?\b|what did you do|test ?case|\bgist\b|fiddle|playground"), _STEPS),
    ),
    Check.EXPECTED_VS_ACTUAL: (
        (_ci(r"expect"), _EXPECTED),
        (
            _ci(
                r"actual"  # "Output" under "Expected output" is not the actual behaviour
                r"|^(?!.*expect).*(?:current|happen|wrong|instead|\bsee\b|\bsaw\b|observed|descri(?:be|ption)"
                r"|problem|output|result)"
            ),
            _ACTUAL,
        ),
    ),
    Check.ENVIRONMENT: (
        (
            _ci(
                r"environment|\benv\b|system|version|platform|\bos\b|operating|browser|device"
                r"|runtime|desktop|smartphone"
            ),
            _ENVIRONMENT,
        ),
    ),
    Check.EVIDENCE: (
        (
            _ci(
                r"^(?!.*expect).*(?:\blogs?\b|error|exception|stack|trace|screenshot|evidence"
                r"|output|crash|console|image|video|recording)"
            ),
            _EVIDENCE,
        ),
    ),
}


def _found(
    heading: re.Pattern[str],
    signal: re.Pattern[str],
    sections: list[tuple[str, str]],
    texts: list[str],
) -> bool:
    return any(heading.search(h) and c.strip() for h, c in sections) or any(map(signal.search, texts))


# Quoted lines in a reply are someone else's words, often the bot's own examples.
# shortcut: also drops "> " lines inside code blocks, parse fences first if real logs get missed
_QUOTE = re.compile(r"^[ \t]*>.*$", re.M)


def check_issue(title: str | None, body: str | None, replies: Sequence[str] = ()) -> CheckResult:
    """Check a bug report's title and body for the four pieces of information in `Check`.

    `replies` are the reporter's own comments, minus quoted lines. A reply can only add information,
    never make a report less complete. `None` or empty input is fine: everything is reported missing.
    """
    sections, text = _parse(_clean(body or ""))
    report = f"{title or ''}\n{text}"
    texts = [report]
    for reply in replies:  # kept apart: an unclosed "<!--" or code block must not swallow the next one
        more_sections, more_text = _parse(_clean(_QUOTE.sub("", reply)))
        sections += more_sections
        texts.append(more_text)
    found = {check for check in Check if all(_found(h, s, sections, texts) for h, s in _RULES[check])}
    # A behaviour bug fully told by steps and expected vs actual needs no error output, unless it
    # mentions an error or crash: then that output is what maintainers need most. Later chat about
    # an error doesn't count, or it would reopen a report that was already complete.
    if {Check.STEPS_TO_REPRODUCE, Check.EXPECTED_VS_ACTUAL} <= found and not _ERRORISH.search(report):
        found.add(Check.EVIDENCE)
    present = tuple(check for check in Check if check in found)
    return CheckResult(present=present, missing=tuple(c for c in Check if c not in present))
