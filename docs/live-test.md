# Live test results

On 2026-12-13 the bot ran on this repository through `.github/workflows/issue-check.yml`, the same
composite action that other repos use. A script opened real issues through the GitHub API, edited
them, waited for the workflow runs, and then checked the labels and bot comments. The test issues
were closed afterwards, and they remain as evidence.

**Result: 11/11 passed.** There were 13 workflow runs, all successful, taking 9-17 s each (11 s on average).

| Test | Issue | Expected | Result |
|---|---|---|---|
| Vague report gets one comment and `needs-info` | [#1](https://github.com/satyamshh967/issue-quality-bot/issues/1) | `needs-info`, 1 comment | ✅ 1 comment asking for all 4 items |
| Complete report (issue form): label only, no comment | [#2](https://github.com/satyamshh967/issue-quality-bot/issues/2) | `ready-for-triage`, 0 comments | ✅ |
| Labeled `question`: skipped entirely | [#3](https://github.com/satyamshh967/issue-quality-bot/issues/3) | no bot labels, 0 comments | ✅ |
| Untouched default template is not accepted | [#4](https://github.com/satyamshh967/issue-quality-bot/issues/4) | `needs-info`, 1 comment | ✅ asks for all 4 items |
| Go-style template, filled in, is recognized | [#5](https://github.com/satyamshh967/issue-quality-bot/issues/5) | `ready-for-triage`, 0 comments | ✅ |
| Shell-injection title and body are handled as plain text | [#7](https://github.com/satyamshh967/issue-quality-bot/issues/7) | `needs-info`, 1 comment, nothing executed | ✅ `INJECTED` appears 0 times in the run log |
| Opened, then edited 2 s later: still ONE comment | [#8](https://github.com/satyamshh967/issue-quality-bot/issues/8) | `needs-info`, 1 comment | ✅ 2 runs, which the `concurrency` group queued one after the other |
| Fixed report: the same comment is edited to say thanks, and the labels swap | [#1](https://github.com/satyamshh967/issue-quality-bot/issues/1) | `ready-for-triage`, same comment id | ✅ |
| Report that loses its details goes back to `needs-info` | [#6](https://github.com/satyamshh967/issue-quality-bot/issues/6) | `needs-info`, 1 comment | ✅ |
| An existing label in different capitals (`Needs-Info`) is reused, then removed | [#9](https://github.com/satyamshh967/issue-quality-bot/issues/9) | `ready-for-triage` | ✅ |

The injection issue (#7) used this title and body:

```text
Crash on save "; echo INJECTED; # $(id)
`whoami` $(echo INJECTED) ${{ github.token }}
```

The run log shows only the bot's summary line, and no command from the issue ran.

## Follow-up: a race the first test missed

The opened-then-edited test above kept the same verdict across both events. A final review asked
what happens when an edit **changes** the verdict before the previous run finishes. Each run had
read the labels from its event payload, which is a snapshot taken before the earlier run changed
them.

| Test | Before the fix | After the fix (commit `8ae4aac`) |
|---|---|---|
| Complete report, edited to vague 2 s later | [#10](https://github.com/satyamshh967/issue-quality-bot/issues/10): ❌ both `needs-info` and `ready-for-triage` | [#12](https://github.com/satyamshh967/issue-quality-bot/issues/12): ✅ `needs-info` only |
| Vague report, edited to complete 2 s later | [#11](https://github.com/satyamshh967/issue-quality-bot/issues/11): ❌ both labels | [#13](https://github.com/satyamshh967/issue-quality-bot/issues/13): ✅ `ready-for-triage` only |

The bot now reads the issue's labels from the API on each run. A unit test pins the behavior.

## Final round before v1.0.0

These tests ran after the last fixes. The full suite above passed again, 11/11
([#18](https://github.com/satyamshh967/issue-quality-bot/issues/18)-[#26](https://github.com/satyamshh967/issue-quality-bot/issues/26)), and so did the race test, 2/2 ([#27](https://github.com/satyamshh967/issue-quality-bot/issues/27), [#28](https://github.com/satyamshh967/issue-quality-bot/issues/28)). New checks:

| Test | Issue | Result |
|---|---|---|
| A UI bug with steps and expected vs actual needs no error output | [#29](https://github.com/satyamshh967/issue-quality-bot/issues/29) | ✅ `ready-for-triage`, no comment (the first try, [#14](https://github.com/satyamshh967/issue-quality-bot/issues/14), was asked for output because its title said "no error"; negated words no longer count) |
| A maintainer adds `needs-info` by hand to a complete report, then the reporter edits | [#15](https://github.com/satyamshh967/issue-quality-bot/issues/15) | ✅ the bot leaves the maintainer's label and posts no comment |
| A label that isn't a skip label (`needs-info`) is added | [#15](https://github.com/satyamshh967/issue-quality-bot/issues/15) | ✅ the run is skipped by the job's `if:` |
| A vague report is labeled `question` afterwards | [#16](https://github.com/satyamshh967/issue-quality-bot/issues/16) | ✅ the bot deletes its comment and removes `needs-info` |
| An issue is deleted after its run has started | (deleted) | ✅ the run ends green with `The issue is gone (HTTP 410)... Nothing to do.` |

## Installed from the v1.0.0 release

The workflow was temporarily replaced with the README's install snippet, verbatim, so GitHub
downloaded the action from `satyamshh967/issue-quality-bot@v1`, with no checkout and only
`issues: write`. On [#31](https://github.com/satyamshh967/issue-quality-bot/issues/31), the vague
report got one comment and `needs-info`. After the reporter fixed it, the same comment became the
thank-you and the label switched to `ready-for-triage`. ✅

## Before v1.1.0

On 2026-12-24 the new 1.1.0 features ran on this repository, driven by hand in the browser. All 7 passed.

| Test | Issue | Result |
|---|---|---|
| The reporter replies with the details instead of editing | [#33](https://github.com/satyamshh967/issue-quality-bot/issues/33) | ✅ the same comment becomes the thank-you, and the labels swap |
| "thanks, I got an error too" on the finished report | [#33](https://github.com/satyamshh967/issue-quality-bot/issues/33) | ✅ nothing changes |
| A report with only one-line placeholders (`OS: N/A`, `Expected: tbd`) | [#34](https://github.com/satyamshh967/issue-quality-bot/issues/34) | ✅ `needs-info`, 1 comment (the version in the title counts as environment) |
| `question` is added | [#34](https://github.com/satyamshh967/issue-quality-bot/issues/34) | ✅ the bot deletes its comment and removes `needs-info` |
| `question` is removed again | [#34](https://github.com/satyamshh967/issue-quality-bot/issues/34) | ✅ checked straight away: `needs-info`, 1 comment |
| Closed, then reopened | [#34](https://github.com/satyamshh967/issue-quality-bot/issues/34) | ✅ checked again, still 1 comment |
| A person removes `needs-info`, then the issue is edited | [#34](https://github.com/satyamshh967/issue-quality-bot/issues/34) | ✅ the label stays off |

60,000 simulated issue histories (random edits, replies, label changes and overlapping runs) never
produced a second bot comment or undid a person's label change. In 25 of them the verdict was out of
date at the end: a maintainer removed `question` and the reporter replied within seconds, so GitHub
dropped the first of the two waiting runs. The next edit corrects it.

zizmor now also reports one high-severity warning, because the workflow listens to `issue_comment`.
That trigger is dangerous when a workflow checks out or runs a commenter's code. This one doesn't.

## Other checks

Run for v1.0.0.

| Check | Tool | Result |
|---|---|---|
| Python security scan | bandit 1.9 | 0 issues |
| Known vulnerabilities in the action's dependencies | pip-audit 2.10 | none |
| Workflow and action scan | zizmor 1.33 | 0 high, 0 medium (1 low, a style suggestion about how the workflow refers to this repo) |
| The pinned action SHAs match their release tags | GitHub API | both match |
| Crafted 64 KB issue bodies, from 80+ patterns, to find slow regexes | timing script | worst case 0.35 s, down from 3.3 s before the fix |
| Fuzzing with 800 random and markdown-shaped issues | hypothesis | never crashes, posts at most one comment, and the comment never repeats issue text |
| A tampered dependency hash | pip `--require-hashes` | install refused |
