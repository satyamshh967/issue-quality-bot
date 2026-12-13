# Roadmap

Version 1 does one job: it checks bug reports for four details and asks for the missing ones.
The plans below are ideas, not promises, and nothing here is built yet. Each version must keep
the v1 rules: one comment per issue, only the built-in `GITHUB_TOKEN`, and install in under 2
minutes.

## v2: per-repo configuration

An optional `.issue-quality.yml` file in the repository will let each project fit the bot to its
own process:

- **Custom sections.** Add checks, such as "Device model" for a mobile app, or turn off ones
  that don't apply.
- **Custom labels.** Rename `needs-info` and `ready-for-triage`, and choose which labels make the
  bot skip an issue.
- **Custom messages.** Write your own comment text, examples and tone, for example in the
  project's language.

Without the file, the bot behaves exactly like v1. A broken config file produces a clear error in
the run log and never a broken comment.

## v3: duplicate detection

When a new bug report arrives, the bot will compare it with open issues using text similarity
(for example TF-IDF and cosine similarity, which need no outside service). If a close match
exists, the comment adds *"This might be the same as #123"*. That saves the reporter from waiting
and saves the maintainer a search.

- It only suggests and never closes an issue.
- It uses a threshold that leans toward missing a duplicate over suggesting a wrong one.
- It will be tested on real duplicate pairs from public projects before it ships.

## v4: smarter checks and an issue-health dashboard

- **Optional LLM check.** The keyword checks can't tell when a section is present but useless
  ("Steps: click stuff"). An opt-in check could ask a language model whether the report is
  clear enough to act on.
  - It would be off by default.
  - It would use the adopter's own API key, kept as a repository secret.
  - It would fall back to v1 behavior if the model is unavailable.
- **Issue-health dashboard.** A dashboard would show:
  - the share of reports that arrive complete;
  - how fast reporters answer the bot;
  - which details are missing most often.

  Maintainers would see whether their issue template is working.
