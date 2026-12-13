# issue-quality-bot

[![CI](https://github.com/satyamshh967/issue-quality-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/satyamshh967/issue-quality-bot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A GitHub Action that checks new bug reports for the four details maintainers need. If any are
missing, it asks the reporter for them in **one** friendly comment. It needs no setup beyond one
workflow file, no secrets and no server.

## The problem

Many bug reports arrive as *"It doesn't work, please fix"*. Before a maintainer can start on the
fix, they have to ask for the steps, the versions and the error message, and then wait days for
answers. Multiply that by hundreds of issues and triage becomes the bottleneck.

issue-quality-bot asks those questions the moment the issue is opened, while the reporter is still
around to answer them.

## How it works

When an issue is opened or edited, the bot reads the title and body and looks for:

| Check | Satisfied by |
|---|---|
| **Steps to reproduce** | a "Steps to reproduce" section, a numbered list, or a code snippet that reproduces the bug |
| **Expected vs actual behavior** | both sides: what should happen *and* what happens instead |
| **Environment** | an OS, browser or runtime name, or a version number like `v2.4.1` |
| **Evidence** | an error message, a log, a stack trace, a code block, or a screenshot |

It understands headings (`###`, **bold**, `Label:`), GitHub issue forms and the default issue
template. Untouched template text, `_No response_`, `N/A` and empty code blocks don't count.

Then it does one of two things:

- **Something missing:** it posts one comment listing only what's missing, with an example for
  each item, and adds the `needs-info` label.
- **Complete:** it adds `ready-for-triage` and removes `needs-info`. A report that was complete
  from the start gets no comment at all.

When the reporter edits the issue, the bot checks it again and **edits its existing comment**. It
never posts a second one. Once everything is there, the comment becomes a thank-you:

> Thanks for reporting this! To help maintainers reproduce and fix it faster, could you edit the issue to add:
>
> - **Steps to reproduce**: the exact steps that trigger the bug, e.g. "1. Open Settings 2. Click Save 3. See the error"
> - **Expected vs actual behavior**: what you expected and what happened instead, e.g. "Expected: the settings are saved. Actual: nothing happens."
> - **Error output or screenshot**: an error message, log snippet, stack trace or screenshot. Paste text inside a code block (between two ``` lines)
>
> This comment updates automatically when you edit the issue.

It skips issues labeled `question`, `enhancement` or `documentation`, issues opened by bots,
and closed issues.

## Install (2 minutes)

Create `.github/workflows/issue-quality.yml` in your repository:

```yaml
name: Issue quality

on:
  issues:
    types: [opened, edited]

permissions: {}

# One run per issue at a time, so two quick edits can't post two comments.
concurrency:
  group: issue-quality-${{ github.event.issue.number }}
  cancel-in-progress: false

jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      issues: write
    steps:
      - uses: satyamshh967/issue-quality-bot@v1
```

Commit it, and the next bug report gets checked. The bot creates the `needs-info` and
`ready-for-triage` labels the first time it needs them. Each run takes about 10 seconds.

Notes:

- **Keep the `concurrency` block.** An action can't set it for you, and without it two edits a
  second apart can both post a comment.
- **Use the built-in token.** The action always uses the job's own `GITHUB_TOKEN`; it doesn't
  take a personal token.
- **Stricter pinning.** For a stricter supply chain, pin the action to a commit SHA instead of
  `@v1`, for example `satyamshh967/issue-quality-bot@<sha> # v1`.

## Configuration

Version 1 has no options. These values are fixed:

| What | Value |
|---|---|
| Labels that make the bot skip an issue | `question`, `enhancement`, `documentation` (any capitals) |
| Label for incomplete reports | `needs-info` |
| Label for complete reports | `ready-for-triage` |
| Events | `opened`, `edited` |

To check only some issues, add an `if:` to the job, for example
`if: contains(github.event.issue.labels.*.name, 'bug')`. Per-repo configuration (custom
sections, labels and messages) is planned. See [ROADMAP.md](ROADMAP.md).

## Demo

The bot runs on this repository. A live test opened real issues and checked the bot's behavior,
and all 11 checks passed. These issues are worth a look:

- [#1](https://github.com/satyamshh967/issue-quality-bot/issues/1): a vague report gets a
  comment. After an edit, the same comment becomes a thank-you.
- [#5](https://github.com/satyamshh967/issue-quality-bot/issues/5): a filled-in Go-style template
  is accepted without a comment.
- [#7](https://github.com/satyamshh967/issue-quality-bot/issues/7): a shell-injection title and
  body are handled as plain text.
- [#8](https://github.com/satyamshh967/issue-quality-bot/issues/8): an issue opened and edited 2
  seconds later still gets one comment.

The full results and the security checks are in [docs/live-test.md](docs/live-test.md).

## Security

- **Untrusted text never reaches a shell.** The issue title and body are read from the event file
  inside Python and never put into a shell command.
- **Least privilege.** The job needs only `issues: write`.
- **The bot never quotes the reporter.** Its comment is always one of a few fixed texts, which a
  fuzz test checks.
- **Locked dependencies.** They are pinned to exact versions and checked by hash, so a tampered
  release is refused.
- **Its own comment only.** It edits a comment only if that comment has its hidden marker *and*
  was written by a bot account, never a human comment that quotes the marker.

## Limitations

- **English only.** It looks for English words like "expected" and "steps". Reports in other
  languages usually get asked for some items they already contain.
- **It's a heuristic.** It looks for signs of each item, not their quality. "Steps: click stuff"
  passes, and an unusual but complete report can be flagged. The comment is phrased as a request,
  so a wrong flag costs the reporter one edit at most.
- **Behavior bugs.** It asks for an error or screenshot even when steps and expected vs actual
  already describe a UI bug fully. In the unseen test set, 3 of 27 reports were flagged only for
  this.
- **Spam.** A spam issue that keeps a template's headings and adds text under them can pass.
- **Labels changed later.** If an issue is relabeled `question` after the bot ran, `needs-info`
  stays until the next edit, because label changes don't trigger the bot.
- **Bug reports only.** Feature requests and questions need one of the skip labels (or an `if:`
  on the job, as shown in Configuration), or they get checked like bugs.

## Development

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                           # 100% coverage, including property-based fuzz tests
```

Layout:

- `src/issue_quality_bot/checker.py` holds the checks. It is pure.
- `src/issue_quality_bot/messages.py` builds the comment text.
- `src/issue_quality_bot/github_client.py` makes the GitHub REST calls.
- `src/issue_quality_bot/main.py` reads the event and wires everything together.

The checker was tuned on 30 real issues from six large projects (vscode, next.js, cpython, react,
deno, pandas). It was then checked on 30 held-out issues from six others (go, rust, kubernetes,
node, tauri, requests), and on a final unseen set of 27 (godot, terminal, cargo, prisma, svelte,
electron). It accepts about 70% of those real reports as they are. Most of the rest never say what
should have happened, so asking for that is fair.

## License

[MIT](LICENSE)
