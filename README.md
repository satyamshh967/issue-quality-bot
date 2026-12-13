# issue-quality-bot

A GitHub Action that checks new bug reports for steps to reproduce, expected vs actual behavior,
environment info and evidence (logs, stack traces, screenshots). If anything is missing, it asks the
reporter in one friendly comment and labels the issue `needs-info`. Once the report is complete, it
switches the label to `ready-for-triage`.

> Status: work in progress. Full install guide coming soon.

## Development

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## License

[MIT](LICENSE)
