# Contributing to Mind the Gap

**English** · [Français](CONTRIBUTING.fr.md)

Thanks for your interest! Issues, discussions and pull requests are welcome in **English or French**. By taking part you agree to follow the [code of conduct](CODE_OF_CONDUCT.md).

## Ways to help

- **Try it and report problems**: open a [bug report](https://github.com/arthurfernandez666/mind-the-gap/issues/new?template=bug_report.yml).
- **Suggest ideas**: start in [Discussions](https://github.com/arthurfernandez666/mind-the-gap/discussions), or open a [feature request](https://github.com/arthurfernandez666/mind-the-gap/issues/new?template=feature_request.yml).
- **Improve the teaching**: the prompts in `server/prompts/`, the taxonomy in `server/taxonomy.yaml` and the topics in `server/topics.yaml` are plain text. Language teachers are very welcome here.
- **Translate**: interface text lives in `client/js/i18n.js`.
- **Write code**: look for issues labelled `good first issue` or `help wanted`.

For anything bigger than a small fix, open an issue or a discussion first so we can agree on the approach.

## Development setup

See [docs/en/self-hosting.md](docs/en/self-hosting.md). In short:

```bash
cd server && cp .env.example .env && uv sync
uv run uvicorn app.main:app --port 8000
python3 -m http.server 5173 --directory ../client
```

Run the tests before opening a pull request:

```bash
cd server && uv run pytest -q
```

Tests never call Claude: no API key needed.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Keep each pull request focused on one change.
3. Add or update tests for server changes.
4. If you change the client, bump `VERSION` in `client/service-worker.js` so installed apps pick up the change.
5. Update the docs (both `docs/en/` and `docs/fr/`) when behaviour changes. If you can only write one language, say so in the pull request and someone will translate.
6. Open the pull request and fill in the template. The tests must pass, and `main` only accepts changes through pull requests.

## Conventions

- **Client**: plain ES modules, no framework and no build step. Build DOM with the `h()` helper in `client/js/ui.js`. Every visible string goes through `t()` with both English and French entries.
- **Server**: Python 3.13, FastAPI, SQLAlchemy 2. Database changes go through an Alembic migration in `server/migrations/versions/`.
- **Claude calls**: always with a structured output (Pydantic schema), and through `server/app/tutor/claude.py`.
- **Comments and commit messages**: English or French are both fine.
- **Accessibility**: keep text contrast at 4.5:1 or more, label icon buttons, and respect `prefers-reduced-motion`.

## Privacy and secrets: non-negotiable

- Never commit secrets (`server/.env`, keys, tokens) or personal data. Use made-up examples (`example.com`).
- Never log transcripts, audio, passwords or tokens.
- Never send a learner's name or email to Claude.
- Every query on learner data must be filtered by the signed-in user.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
