"""Decide whether a bug report contains what maintainers need. Pure functions, no network.

Each piece of information is found in one of two ways:

1. A section heading that names it ("### Steps to reproduce", "**Expected behavior**",
   "Environment:", or an inline "OS: Windows 11") with real content under it.
2. A clear signal anywhere in the text: a numbered list, "expected ... but got", an OS name,
   a stack trace, a screenshot link, and so on.

Template filler (HTML comments, "_No response_", GitHub's default-template placeholders, empty
code blocks) is removed first, so an untouched template never passes.
"""

import re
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

_HTML_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
# Lines from GitHub's default bug template and issue forms that mean "not filled in".
_PLACEHOLDER = re.compile(
    r"^.*(?:\[e\.?g\.?[,\s]|'\.{3,}'|a clear and concise description"
    r"|if applicable, add screenshots|add any other context about the problem"
    r"|steps to reproduce the behaviou?r).*$"
    r"|^[ \t]*\d+[.)][ \t]*see error\.?[ \t]*$"
    r"|^[ \t]*_no response_[ \t]*$",
    re.I | re.M,
)
_EMPTY_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[^\n]*\n(?:[ \t]*\n)*? {0,3}\1[ \t]*$", re.M)


def _clean(body: str) -> str:
    text = _HTML_COMMENT.sub("", body.replace("\r\n", "\n"))
    return _EMPTY_FENCE.sub("", _PLACEHOLDER.sub("", text))


# --- markdown sections ------------------------------------------------------------------------

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ATX_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)[ \t#]*$")
_BOLD_HEADING = re.compile(r"^[ \t]*(\*\*|__)(.+?)\1[ \t]*:?[ \t]*$")
# "Label: value", optionally bulleted or bold: "- **OS:** Windows". An empty value makes it a heading.
_LABEL = re.compile(
    r"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*|__)?([A-Za-z][\w /&'.-]{0,40}?)(?:\*\*|__)?[ \t]*:(?:\*\*|__)?[ \t]*(.*)$"
)


def _heading(line: str) -> str | None:
    if m := _ATX_HEADING.match(line):
        return m[1]
    if m := _BOLD_HEADING.match(line):
        return m[2]
    if (m := _LABEL.match(line)) and not m[2]:
        return m[1]
    return None


def _parse(text: str) -> tuple[list[tuple[str, str]], str]:
    """Split markdown into (heading, content) pairs, plus all text that isn't a heading.

    An inline "Label: value" line stays in the text and also becomes its own tiny section, so
    "OS: Windows 11" counts like a heading. Lines inside code blocks are never headings.
    """
    sections: list[tuple[str, list[str]]] = [("", [])]
    inline: list[tuple[str, str]] = []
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
        elif m := _LABEL.match(line):
            inline.append((m[1], m[2]))
        sections[-1][1].append(line)

    pairs = [(heading, "\n".join(lines)) for heading, lines in sections] + inline
    return pairs, "\n".join(line for _, lines in sections for line in lines)


# --- rules ------------------------------------------------------------------------------------


def _ci(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I | re.M)


_STEPS = _ci(
    r"^[ \t]*\d+[.)][ \t]+\S.*\n(?:[ \t]*\n)*[ \t]*\d+[.)][ \t]+\S"  # numbered list, 2+ items
    r"|\b(?:steps? to repro(?:duce)?|how to reproduce|to reproduce|repro(?:duction)? steps)\b"
)
_EXPECTED = _ci(r"\bexpect(?:s|ed|ing|ation)?\b|\bshould\b|\bsupposed to\b")
_ACTUAL = _ci(
    r"\bactual\b|\binstead\b|\bgot\b|\bobserved\b|\bwhat happen(?:s|ed)\b|\bcurrent behaviou?r\b"
    r"|\bbut\b[^\n]{0,60}?\b(?:get|gets|see|saw|shows?|showed|returns?|returned|throws?|threw"
    r"|crash(?:es|ed)?|fails?|failed|hangs?|freezes?|errors?)\b"
)
_ENVIRONMENT = _ci(
    r"\b(?:windows|macos|mac ?os|os ?x|linux|ubuntu|debian|fedora|centos|android|ios|ipados"
    r"|chrome|chromium|firefox|safari|(?:microsoft|ms) edge|opera|brave"
    r"|node(?:\.?js)?|python|java|jdk|dotnet|ruby|php|deno|bun|golang|rustc|kotlin|swift)\b"
    r"|(?<!\w)\.net\b|\bversion\s*:?\s*v?\d|\bv\d+(?:\.\d+)+\b|\b\d+\.\d+\.\d+\b"
)
_EVIDENCE = _ci(
    r"^ {0,3}(?:`{3,}|~{3,})[^\n]*\n\s*\S"  # code block with content (empty ones were removed)
    r"|!\[[^\]]*\]\(\S+?\)|<img\b|https?://\S+\.(?:png|jpe?g|gif|webp)\b"  # images
    r"|https?://github\.com/user-attachments/"  # drag-and-drop uploads
    r"|\w*(?:error|exception):|Traceback \(most recent call last\)|\bpanic:"
    r"|^[ \t]+at [\w.$<>]+ ?\(.*:\d+"  # JS / Java stack frame
    r"|(?-i:\b(?:ERROR|FATAL)\b)|\bexit(?:ed)? (?:with )?(?:code|status) \d+|\bsegmentation fault\b"
)

# Each check needs every one of its parts; a part is (heading pattern, free-text pattern).
_RULES: dict[Check, tuple[tuple[re.Pattern[str], re.Pattern[str]], ...]] = {
    Check.STEPS_TO_REPRODUCE: ((_ci(r"reproduc|\brepro\b|\bsteps?\b"), _STEPS),),
    Check.EXPECTED_VS_ACTUAL: (
        (_ci(r"expect"), _EXPECTED),
        (_ci(r"actual|current|what happen|observed|descri(?:be|ption)|problem"), _ACTUAL),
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
    text: str,
) -> bool:
    return any(heading.search(h) and c.strip() for h, c in sections) or bool(signal.search(text))


def check_issue(title: str | None, body: str | None) -> CheckResult:
    """Check a bug report's title and body for the four pieces of information in `Check`.

    `None` or empty input is fine: everything is reported missing.
    """
    sections, text = _parse(_clean(body or ""))
    text = f"{title or ''}\n{text}"
    present = tuple(
        check for check in Check if all(_found(h, s, sections, text) for h, s in _RULES[check])
    )
    return CheckResult(present=present, missing=tuple(c for c in Check if c not in present))
