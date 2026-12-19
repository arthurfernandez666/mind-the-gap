# Configuration

**English** · [Français](../fr/configuration.md)

The server reads its settings from `server/.env` (template: [`server/.env.example`](../../server/.env.example)). Environment variables take precedence over `.env`, except `ANTHROPIC_*` settings, which come only from `.env`.

## Accounts and security

| Setting | Default | Purpose |
|---|---|---|
| `ADMIN_EMAIL` | (required) | Admin account, created at startup if missing. |
| `JWT_SECRET` | (required, ≥ 32 chars) | Signs access tokens. |
| `ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime. |
| `REFRESH_TOKEN_DAYS` | `30` | Refresh token lifetime. |
| `INVITE_TOKEN_HOURS` | `72` | Invitation link lifetime. |
| `RESET_TOKEN_MINUTES` | `30` | Password reset link lifetime. |
| `LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_MINUTES` | `5` / `15` | Sign-in rate limit. |

## Client and addresses

| Setting | Default | Purpose |
|---|---|---|
| `CLIENT_ORIGINS` | `http://localhost:5173` | Pages allowed to call the API (CORS), comma-separated. |
| `CLIENT_URL` | `http://localhost:5173/` | Client address used in emails. |
| `SERVER_PUBLIC_URL` | empty | HTTPS address of this server, added to invitation links. |
| `RP_NAME` | `Mind the Gap` | Name shown when creating a passkey. |

## Speech

| Setting | Default | Purpose |
|---|---|---|
| `WHISPER_MODEL` | `small.en` | faster-whisper model: `tiny.en`, `base.en`, `small.en`, `medium.en`, `large-v3-turbo`… Bigger is more accurate and slower. |
| `WHISPER_COMPUTE_TYPE` | `int8` | Precision used for inference. |
| `MAX_AUDIO_SECONDS` | `240` | Longest accepted recording. |

## Claude

| Setting | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty | Claude API key. |
| `ANTHROPIC_BASE_URL` | empty | Proxy base URL (a trailing `/v1` is removed). |
| `ANTHROPIC_AUTH_TOKEN` | empty | Proxy token, sent as `Authorization: Bearer`. Requires `ANTHROPIC_BASE_URL`. |
| `ANTHROPIC_EXTRA_HEADERS` | empty | Extra headers, as `Name: value; Other: value`. |
| `ANTHROPIC_PROMPT_CACHING` | `true` | Prompt caching; turn off if your proxy rejects it. |
| `MODEL_ANALYSIS` | `claude-opus-5-5` | Model for analysis and final feedback. |
| `MODEL_FAST` | `claude-haiku-5-5` | Model for exercises, quick checks and conversation replies. |
| `ANALYSIS_EFFORT` | `medium` | Effort level for the analysis model. |

Check the connection with `uv run python -m app.tutor.check`.

## Data and email

| Setting | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/app.db` | SQLite database. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | empty, `587` | Outgoing email. Empty host: emails go to the log. |

## Content files

These files in `server/` are plain text and easy to improve without touching code:

- `prompts/*.md`: instructions given to Claude for each task.
- `taxonomy.yaml`: the skills and error categories used to track progress.
- `topics.yaml`: the themes and speaking topics.
