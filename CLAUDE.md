# issue-quality-bot

A GitHub Action (Python 3.11+) that checks new, edited or reopened bug reports (and the reporter's replies) for four things (steps to
reproduce, expected vs actual behavior, environment, evidence). It posts or updates ONE comment
listing what's missing and toggles the `needs-info` / `ready-for-triage` labels.

## Layout
- `src/issue_quality_bot/checker.py`: pure check functions and the `CheckResult` dataclass. No network.
- `src/issue_quality_bot/messages.py`: builds the comment text. Pure.
- `src/issue_quality_bot/github_client.py`: GitHub REST calls through `requests`.
- `src/issue_quality_bot/main.py`: reads the event payload and wires everything together.
- `action.yml`: composite action that other repos use. `action-requirements.txt`: exact dependency pins it installs with. `.github/workflows/`: this repo's own workflows.
- `tests/fixtures/`: sample issue bodies (`good_*`, `bad_*`, edge cases).

## Commands
- Setup: `python -m venv .venv` and activate it, then `pip install -e ".[dev]"`
- Tests and coverage: `pytest`

## Rules
- The checker and the message builder stay pure. Network code lives only in `github_client.py`.
- Every checker rule comes with tests: good, bad, and edge cases (empty body, templates, code blocks, non-English).
- The bot finds its own comment by the hidden marker `<!-- issue-quality-bot -->`. Never post a second comment.
- Use only `GITHUB_TOKEN`. Never interpolate issue title or body (`${{ github.event.issue.* }}`) into a workflow `run:` step.
- Bot comments: friendly, short, never accusatory.
- Type hints and docstrings on public functions. Small commits, one per working step.
