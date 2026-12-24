# Roadmap

The bot does one job: it checks bug reports for four details and asks for the missing ones. The
ideas below are not promises, and each must keep the rules: one comment per issue, only the
built-in `GITHUB_TOKEN`, and install in under 2 minutes.

## Shipped in 1.1

- Replies from the reporter count, not only edits.
- Inputs for the label names and the "not a bug report" labels.
- A dry run that shows what the bot would do without changing anything.

See [CHANGELOG.md](CHANGELOG.md).

## Next, if users ask for it

Open an issue with your use case. A real repository that needs one of these is what moves it up.

- **Turn off a check.** For example, no "Environment" for a hosted web service.
- **Custom message text**, for example in the project's language.
- **Duplicate hints.** *"This might be the same as #123"*, from text similarity with open issues.
  It would only suggest, never close, and lean toward missing a duplicate over a wrong guess.
- **A smarter check through GitHub Models**, which works with the built-in token: it could tell
  that "Steps: click stuff" is not enough. It would be off by default and fall back to the keyword
  checks.

## Not planned

- **A dashboard.** A search for `label:needs-info` already lists the incomplete reports.
- **A config file.** The action's inputs cover the settings without a file to parse.
