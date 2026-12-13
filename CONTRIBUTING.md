# Contributing

Thanks for helping! Bug reports, false positives ("the bot asked for something my report already
had") and ideas are all useful. Please use the issue forms.

## Development

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                           # must stay at 100% coverage
```

## Ground rules

- The checker (`checker.py`) and the message builder (`messages.py`) stay pure: no network.
- Every checker change comes with tests: a case it must catch and a case it must leave alone.
  A real issue that the bot got wrong makes the best test.
- The bot never posts a second comment, and it never quotes the reporter's text.
- Comments stay friendly and short.
- One small commit per change.

Larger ideas are listed in [ROADMAP.md](ROADMAP.md). Open an issue before starting on one.
