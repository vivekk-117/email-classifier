# Contributing to Syndicate Inbox OS

Thank you for contributing! Follow these guidelines to keep the codebase clean, tested, and secure.

---

## Local Development Setup

```bash
git clone https://github.com/vivekk-117/Email_Classifier.git
cd Email_Classifier
python3 -m venv .venv
source .venv/bin/activate

pip install -r pipeline_worker/requirements.txt
pip install -r dashboard/requirements.txt
pip install pytest
```

## Running Tests

All unit tests use mocks for external services (Gmail API, Groq API, PostgreSQL) so they run offline in seconds:

```bash
pytest
```

## Security Rules

- **Never commit secrets:** Do not commit `.env`, `credentials/credentials.json`, `credentials/token.json`, or API keys.
- Before pushing, run `git status` and `git diff` to ensure no credential files or tokens are staged.

## Pull Request Checklist

1. Add or update unit tests in `tests/` for any new logic or bug fixes.
2. Ensure `pytest` passes cleanly with zero failures.
3. Update `README.md` or `docs/` if you change configuration variables, categories, or database schema.
4. Keep changes focused and well-documented.
