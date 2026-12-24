# Changelog

## 1.1.0

**Upgrading from 1.0:** copy the updated workflow from the README. The bot's comment now invites
reporters to reply, and the 1.0 workflow doesn't listen for replies. Everything else works as before.

- **Replies count.** When the reporter answers the bot in a comment instead of editing the issue,
  the bot checks again. Only the reporter's own comments count, only on issues the bot has already
  checked, and quoted lines don't.
- **Inputs.** `needs-info-label`, `ready-label` and `skip-labels` fit the bot to a repo's own
  labels.
- **Dry run.** `dry-run: true` changes nothing and works with `issues: read`. The run's summary
  page shows the verdict and the comment the bot would post.
- **Run summary.** Every run writes its verdict to the run's summary page.
- **Reopened and relabeled issues** are checked straight away: a reopened issue that still lacked
  details, and an issue whose last skip label (`question`, ...) is removed.
- **"What went wrong" headings** count as the actual behavior.
- **Placeholders on one line**, like `OS: N/A` or `Expected: tbd`, no longer count as filled in.
- **Removed labels stay off.** If a maintainer removes `needs-info` or `ready-for-triage` by hand,
  the bot no longer puts it back at the next edit.

## 1.0.0

First release: checks bug reports for steps to reproduce, expected vs actual behavior,
environment and evidence, keeps one comment up to date, and toggles `needs-info` /
`ready-for-triage`.
