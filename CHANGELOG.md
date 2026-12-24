# Changelog

## 1.1.0

Everything is backward compatible: `@v1` users get it without changing anything. To use the new
triggers (replies, reopened, unlabeled), copy the updated workflow from the README.

- **Replies count.** When the reporter answers the bot in a comment instead of editing the issue,
  the bot checks again. Only the reporter's own comments count, and quoted lines don't.
- **Inputs.** `needs-info-label`, `ready-label` and `skip-labels` fit the bot to a repo's own
  labels.
- **Dry run.** `dry-run: true` changes nothing and works with `issues: read`. The run's summary
  page shows the verdict and the comment the bot would post.
- **Run summary.** Every run writes its verdict to the run's summary page.
- **Reopened and relabeled issues** are checked straight away: a reopened issue, and an issue
  whose last skip label (`question`, ...) is removed.

## 1.0.0

First release: checks bug reports for steps to reproduce, expected vs actual behavior,
environment and evidence, keeps one comment up to date, and toggles `needs-info` /
`ready-for-triage`.
