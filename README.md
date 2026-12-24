# issue-quality-bot

[![CI](https://github.com/satyamshh967/issue-quality-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/satyamshh967/issue-quality-bot/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/satyamshh967/issue-quality-bot)](https://github.com/satyamshh967/issue-quality-bot/releases)
[![Coverage: 100%](https://img.shields.io/badge/coverage-100%25-brightgreen.svg)](.github/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A GitHub Action that checks new bug reports for the four details maintainers need. If any are
missing, it asks the reporter for them in **one** friendly comment. It needs no setup beyond one
workflow file, no secrets and no server.

![A vague bug report, "The app crashes every time I click Save", gets one bot comment listing the four missing details with examples, and the needs-info label](docs/images/bot-asks.png)

**Try it:** [open a bug report in this repository](https://github.com/satyamshh967/issue-quality-bot/issues/new)
and the bot answers in about 10 seconds.

## The problem

Many bug reports arrive as *"It doesn't work, please fix"*. Before a maintainer can start on the
fix, they have to ask for the steps, the versions and the error message, and then wait days for
answers. Multiply that by hundreds of issues and triage becomes the bottleneck.

issue-quality-bot asks those questions the moment the issue is opened, while the reporter is still
around to answer them.

### Why not just make issue-form fields required?

Required fields help, and the bot works with them. But a required field accepts "idk" or "latest",
and many reports never pass through the form at all: blank issues, issues opened through the API
or the CLI, and repos that use markdown templates. The bot reads what was actually written,
wherever it came from, and asks only for what is missing.

## How it works

When an issue is opened or edited, the bot reads the title, the body and the reporter's replies,
and looks for:

| Check | Satisfied by |
|---|---|
| **Steps to reproduce** | a "Steps to reproduce" section, a numbered list, or a code snippet that reproduces the bug |
| **Expected vs actual behavior** | both sides: what should happen *and* what happens instead |
| **Environment** | an OS, browser or runtime name, or a version number like `v2.4.1` |
| **Evidence** | an error message, a log, a stack trace, a code block, or a screenshot. Not needed for a behavior bug that has steps and expected vs actual and mentions no error or crash: there, the description is the evidence |

It understands headings (`###`, **bold**, `Label:`), GitHub issue forms and the default issue
template. Untouched template text, `_No response_`, `N/A` and empty code blocks don't count.

Then it does one of two things:

- **Something missing:** it posts one comment listing only what's missing, with an example for
  each item, and adds the `needs-info` label.
- **Complete:** it adds `ready-for-triage` and removes `needs-info`. A report that was complete
  from the start gets no comment at all.

When the reporter edits the issue **or replies in a comment**, the bot checks it again and
**edits its existing comment**. It never posts a second one. Once everything is there, the comment
becomes a thank-you and the labels swap:

![After the reporter adds the details, the same comment now says "Thanks for adding the details! This report has everything maintainers need and is ready for triage", and needs-info is replaced by ready-for-triage](docs/images/bot-thanks.png)

Replies count only from the person who opened the issue, only while the bot is waiting for details,
and without the lines they quote. So a "thanks!" on an old issue, or a chat on a finished report,
never sets the bot off.

It skips issues opened by bots, and closed issues. Issues labeled `question`, `enhancement` or
`documentation` aren't bug reports, so the bot leaves them alone. If an issue gets one of these
labels later, the bot removes its comment and its labels. If the label is taken off again, the bot
checks the issue straight away.

**Maintainers have the last word.** If a person adds or removes `needs-info` or
`ready-for-triage` by hand, against the bot's verdict, the bot leaves that issue alone. It changes
no labels and posts or edits no comment.

## Install (2 minutes)

Create `.github/workflows/issue-quality.yml` in your repository:

```yaml
name: Issue quality

on:
  issues:
    types: [opened, edited, reopened, labeled, unlabeled]
  issue_comment:
    types: [created, edited]

permissions: {}

jobs:
  check:
    # Comments count only from the reporter; label changes only for the "not a bug report" labels.
    if: >-
      github.event_name == 'issue_comment'
      && !github.event.issue.pull_request
      && github.event.comment.user.login == github.event.issue.user.login
      || github.event_name == 'issues'
      && (!contains(fromJSON('["labeled", "unlabeled"]'), github.event.action)
      || contains(fromJSON('["question", "enhancement", "documentation"]'), github.event.label.name))
    # One run per issue at a time, so two quick edits can't post two comments.
    concurrency:
      group: issue-quality-${{ github.event.issue.number }}
      cancel-in-progress: false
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

- **Keep the `concurrency` block, at job level.** An action can't set it for you, and without it
  two edits a second apart can both post a comment. At workflow level, an unrelated label event
  could take a queued edit's place, so that edit would never be checked.
- **Keep the `if:`.** Without it, every label change and every comment by someone else starts a
  run that does nothing.
- **Use the built-in token.** The action always uses the job's own `GITHUB_TOKEN`; it doesn't
  take a personal token.
- **Stricter pinning.** For a stricter supply chain, pin the action to a commit SHA instead of
  `@v1`, for example `satyamshh967/issue-quality-bot@<sha> # v1`.

### Try it first, without touching your issues

Add `dry-run: true` and lower the permission to `issues: read`. The bot then only reads. Each
run's summary page shows its verdict and the exact comment it would post. Remove both changes
when you like what you see.

```yaml
    permissions:
      issues: read
    steps:
      - uses: satyamshh967/issue-quality-bot@v1
        with:
          dry-run: true
```

## Configuration

Everything is optional. Without inputs the bot behaves exactly as described above.

| Input | Default | What it does |
|---|---|---|
| `needs-info-label` | `needs-info` | Label for incomplete reports |
| `ready-label` | `ready-for-triage` | Label for complete reports |
| `skip-labels` | `question, enhancement, documentation` | Comma-separated labels that mean "not a bug report". Replaces the default list |
| `dry-run` | `false` | `true` changes nothing: the run's summary page shows the verdict and the comment it would post |

```yaml
    steps:
      - uses: satyamshh967/issue-quality-bot@v1
        with:
          needs-info-label: "status: needs info"
          skip-labels: "kind/feature, kind/question"
```

If you change `skip-labels`, put the same labels in the job's `if:` list, so adding or removing one
of them starts a run.

To check only some issues, wrap the job's condition, for example:
`if: (<the condition above>) && contains(github.event.issue.labels.*.name, 'bug')`.

### Close reports that never get their details

The bot never closes issues. To close ones that stay incomplete, pair it with
[actions/stale](https://github.com/actions/stale), limited to the `needs-info` label:

```yaml
name: Close incomplete reports
on:
  schedule:
    - cron: "0 3 * * *"
permissions: {}
jobs:
  stale:
    runs-on: ubuntu-latest
    permissions:
      actions: write # lets actions/stale remember where it stopped
      issues: write
    steps:
      - uses: actions/stale@v11
        with:
          only-labels: needs-info
          days-before-stale: 14
          days-before-close: 7
          days-before-pr-stale: -1
          stale-issue-message: >-
            This report still needs some details, so it will be closed in 7 days.
            Add them and it stays open.
```

## Demo

The bot runs on this repository. Live tests opened real issues and checked the bot's behavior,
and every check passed in the end. These issues are worth a look:

- [#32](https://github.com/satyamshh967/issue-quality-bot/issues/32): the demo in the screenshots
  above, from vague report to thank-you.
- [#1](https://github.com/satyamshh967/issue-quality-bot/issues/1): a vague report gets a
  comment. After an edit, the same comment becomes a thank-you.
- [#5](https://github.com/satyamshh967/issue-quality-bot/issues/5): a filled-in Go-style template
  is accepted without a comment.
- [#7](https://github.com/satyamshh967/issue-quality-bot/issues/7): a shell-injection title and
  body are handled as plain text.
- [#8](https://github.com/satyamshh967/issue-quality-bot/issues/8): an issue opened and edited 2
  seconds later still gets one comment.
- [#15](https://github.com/satyamshh967/issue-quality-bot/issues/15): a maintainer's `needs-info`
  survives the reporter's edit.
- [#16](https://github.com/satyamshh967/issue-quality-bot/issues/16): labeled `question`
  afterwards, so the bot removes its comment and label.

The full results and the security checks are in [docs/live-test.md](docs/live-test.md).

## Security

- **Untrusted text never reaches a shell.** The issue title and body are read from the event file
  inside Python and never put into a shell command.
- **Least privilege.** The job needs only `issues: write`.
- **The bot never quotes the reporter.** Its comment is always one of a few fixed texts, which a
  fuzz test checks.
- **Locked dependencies.** They are pinned to exact versions and checked by hash, so a tampered
  release is refused.
- **Its own comment only.** It edits or deletes a comment only if that comment has its hidden
  marker *and* was written by GitHub Actions. A person's comment, or another app's comment, that
  quotes the marker is never touched.
- **Up-to-date pins.** Dependabot keeps the action and dependency pins current, after a 7-day
  cooldown, so a bad release is usually caught before it lands.

## Limitations

- **English only.** It looks for English words like "expected" and "steps". Reports in other
  languages usually get asked for some items they already contain.
- **It's a heuristic.** It looks for signs of each item, not their quality. "Steps: click stuff"
  passes, and an unusual but complete report can be flagged. The comment is phrased as a request,
  so a wrong flag costs the reporter one edit at most.
- **Spam.** A spam issue that keeps a template's headings and adds text under them can pass.
- **Template labels count as a person's.** If an issue template adds `needs-info` or
  `ready-for-triage` automatically, the bot treats that label as set by hand and leaves the issue
  alone.
- **Older issues.** An issue from before you installed the bot is checked the first time someone
  edits its title or text.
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
electron). It accepts 71 of those 87 real reports (82%) as they are. Most of the rest never say
what should have happened or which version they use, so asking for that is fair.

## License

[MIT](LICENSE)
